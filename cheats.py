"""
Funcoes do trainer do Monster Hunter: World (versao 421810). Use SOMENTE OFFLINE.
So le e escreve dados na memoria do jogo; nao altera codigo e nao usa rede.

Enderecos e estruturas: HunterPie (github.com/HunterPie/HunterPie, Apache-2.0).
"""
import ctypes
import json
import os
import struct
import threading
import time

import trainer as t

t.VK.update({"PAGEUP": 0x21, "PAGEDOWN": 0x22})

EQ = 0x050139A0
MAX_ZENNY = 99_999_999
MAX_POINTS = 9_999_999

# tipos de arma do jogo
DUAL_BLADES, LONG_SWORD, SWITCH_AXE, CHARGE_BLADE, INSECT_GLAIVE = 2, 3, 8, 9, 10

# buffs positivos (flauta, amigato, consumiveis, habilidades). Sem debuffs.
BUFF_OFFSETS = (
    list(range(0x38, 0x6C, 4)) + list(range(0x80, 0xDC, 4)) + list(range(0xE4, 0x100, 4))
    + list(range(0x10C, 0x140, 4)) + list(range(0x144, 0x164, 4))
    + [0x690, 0x694, 0x698, 0x6A0, 0x6B0, 0x6C4, 0x6C8, 0x6CC, 0x6D0, 0x6EC, 0x6F0,
       0x6F8, 0x6FC, 0x708, 0x718, 0x71C, 0x730, 0x738, 0x754, 0x764, 0x76C, 0x770,
       0x788, 0x79C, 0x7A0, 0x7C8, 0xFC4, 0xFC8]
)


def chain(g, *offsets):
    return g.resolve({"offsets": offsets})


def rd(g, addr, typ):
    return g.read_val(addr, typ) if addr else None


def wr(g, addr, typ, value):
    return g.write_val(addr, typ, value) if addr else False


def rd_ptr(g, addr):
    raw = g.read(addr, 8) if addr else None
    return struct.unpack("<Q", raw)[0] if raw else 0


def hold(g, addr, state, key):
    """Mantem um cronometro no maior valor visto enquanto ele estiver ativo."""
    value = rd(g, addr, "float")
    if value is None or not 0 < value < 1e6:
        state.pop(key, None)
        return
    best = max(state.get(key, value), value)
    state[key] = best
    if value < best:
        wr(g, addr, "float", best)


def weapon(g):
    """(endereco da arma, tipo) ou (None, None)."""
    addr = chain(g, EQ, 0x50, 0xC0, 0x8, 0x78, 0x2E8)
    return addr, rd(g, addr, "uint8")


def mechanics(g, wanted):
    """Dados da arma, apenas se o tipo equipado for o esperado."""
    if weapon(g)[1] != wanted:
        return None
    return chain(g, EQ, 0x50, 0x76B0, 0x0)


# ------------------------------------------------------------------ cacador
def _copy_max(g, current_off, max_off):
    hud = chain(g, EQ, 0x50, 0x7630, 0x0)
    if not hud:
        return
    top = rd(g, hud + max_off, "float")
    if top and 0 < top <= 1000:
        wr(g, hud + current_off, "float", top)


def health(g, state):
    _copy_max(g, 0x64, 0x60)


def stamina(g, state):
    _copy_max(g, 0x12C, 0x130)


def sharpness(g, state):
    kind = weapon(g)[1]
    if kind is None or kind > INSECT_GLAIVE:      # arco e bowguns nao tem fio
        return
    data = chain(g, EQ, 0x50, 0x98, 0x10, 0x70, 0x18, 0x550, 0x0)
    if not data:
        return
    level = rd(g, data + 0x20FC, "int32")
    value = rd(g, data + 0x20F8, "int32")
    if level is None or not 0 <= level <= 6 or value is None or not 0 < value <= 1000:
        return
    if state.get("weapon") != (data, kind):       # trocou de arma
        state.clear()
        state["weapon"] = (data, kind)
    if "best" not in state or value > state["best"]:
        state["best"], state["level"] = value, level
    elif level < state["level"]:
        # So repoe quando a cor cai. Repor a cada golpe faz o jogo mostrar o
        # efeito de afiar o tempo todo.
        wr(g, data + 0x20F8, "int32", state["best"])


def _mantles(g):
    addr = weapon(g)[0]
    tools = chain(g, EQ, 0x50, 0x80, 0x80, 0x18, 0x460)
    if not addr or not tools:
        return None, []
    ids = [rd(g, addr + 0x34, "int32"), rd(g, addr + 0x38, "int32")]
    return tools, [i for i in ids if i is not None and 0 <= i < 20]


def mantle_no_cooldown(g, state):
    tools, ids = _mantles(g)
    for i in ids:
        addr = tools + 0x99C + 4 * i
        value = rd(g, addr, "float")
        if value and 0 < value <= 1000:
            wr(g, addr, "float", 0.0)


def mantle_duration(g, state):
    tools, ids = _mantles(g)
    for i in ids:
        hold(g, tools + 0xA8C + 4 * i, state, i)


# ---------------------------------------------------------------- patches de codigo
# Refeitos de scripts das tabelas .CT (lidas como texto, nunca rodadas no Cheat Engine).
# Cada patch e uma lista de pontos:
#   ("hook", sequencia, bytes trocados, codigo antes da instrucao original): o jogo salta
#       para um desvio que roda o codigo novo + as instrucoes originais e volta.
#   ("bytes", sequencia, bytes novos): troca os primeiros bytes da sequencia.
# Antes de gravar, todos os pontos sao conferidos; desligar devolve os bytes originais.

# Baseado em "Ignore Crafting Requirements" (Squall8), 1FRMonsterHunterWorld_IB.CT.
# O original gravava 0 na receita guardada na memoria (ficava zerada ate fechar o jogo).
# Aqui so o numero LIDO vira 0; a receita nao muda e desligar volta tudo na hora.
CRAFT_HOOKS = (
    # quantidade pedida (+28): mov rdi,1 (como no original) + mov ebx,0 no lugar da leitura
    ("0F B6 5C 01 28", "48 C7 C7 01 00 00 00 BB 00 00 00 00", True),
    ("0F B6 C2 48 8B 74 24 40", "B2 01", False),                 # conferencia sempre "pode"
)
CRAFT_SWAPS = (
    ("0F B6 5C 01 2C", "BB 00 00 00 00"),                        # quantidade (+2C): mov ebx,0
    ("44 0F B6 74 28 20", "41 BE 00 00 00 00"),                  # aumentos (+20): mov r14d,0
    ("74 4B 48 8B 84 24 B8 00 00 00", "90 90"),                  # saltos trocados por NOP NOP
    ("EB 1A 48 8B 84 24 C0 00 00 00", "90 90"),
)
CRAFT_NOPS = tuple(p for p, _ in CRAFT_SWAPS)
CRAFT = [("hook", p, len(p.split()), pre, rep) for p, pre, rep in CRAFT_HOOKS] + \
        [("bytes", p, new) for p, new in CRAFT_SWAPS]

# "Wyvernheart Rapidfire" (Squall8), 1FRMonsterHunterWorld_IB.CT: zera o intervalo
# entre tiros (mov dword [rbx+9A4],0) antes de o jogo ler esse valor.
# DESATUALIZADO: nesta versao a sequencia nao existe; ha 2 parecidas com +9C4\n# (exe+1894187 e exe+1916D26). Falta descobrir no jogo qual e a do Wyvernheart.
HBG_RAPID = [("hook", "F3 0F 10 83 A4 09 00 00 F3 0F 58 86", 8, "C7 83 A4 09 00 00 00 00 00 00")]

HERE = t.app_dir()
PATCH_FILE = os.path.join(HERE, "patch_ligado.json")            # forja
HBG_FILE = os.path.join(HERE, "patch_ligado_hbg.json")          # Heavy Bowgun


def _hex(text):
    return bytes.fromhex(text.replace(" ", ""))


def _jmp(src, dst):
    return b"\xE9" + struct.pack("<i", dst - (src + 5))


def _sites(g, spec):
    """Endereco de cada ponto. None se faltar algum."""
    sites = [g.find_code(entry[1]) for entry in spec]
    return sites if all(sites) else None


def _plan(spec, sites, stub_base):
    """Lista (endereco, bytes originais, bytes novos) e o codigo dos desvios."""
    edits, stubs = [], b""
    for entry, site in zip(spec, sites):
        if entry[0] == "hook":
            _, pattern, length, prefix = entry[:4]
            replace = len(entry) > 4 and entry[4]         # True: o codigo novo substitui o original
            orig = _hex(pattern)[:length]
            stub_at = stub_base + len(stubs)
            body = _hex(prefix) + (b"" if replace else orig)
            stub = body + _jmp(stub_at + len(body), site + length)
            stubs += stub + b"\xCC" * (-len(stub) % 16)
            edits.append((site, orig, _jmp(site, stub_at) + b"\x90" * (length - 5)))
        else:
            new = _hex(entry[2])
            edits.append((site, _hex(entry[1])[:len(new)], new))
    return edits, stubs


def _remember(g, edits, path):
    """Anota o patch em disco: se o trainer fechar de repente, o proximo sabe desfazer."""
    if not edits:
        if os.path.exists(path):
            os.remove(path)
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"pid": g.pid, "edits": [[a, o.hex(), n.hex()] for a, o, n in edits]}, f)


def _adopt(g, path):
    """Patch deixado por um trainer anterior neste mesmo jogo aberto."""
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return []
    if saved.get("pid") != g.pid:
        _remember(g, [], path)                  # era de outra vez que o jogo foi aberto
        return []
    edits = [(a, bytes.fromhex(o), bytes.fromhex(n)) for a, o, n in saved["edits"]]
    return edits if all(g.read(a, len(n)) == n for a, _, n in edits) else []


def _patch_on(g, state, spec, path):
    """Liga o patch uma vez. Confere todos os bytes antes de gravar qualquer coisa."""
    if state.get("edits") or state.get("failed"):
        return
    adopted = _adopt(g, path)
    if adopted:
        state["edits"] = adopted
        return
    sites = _sites(g, spec)
    stub_base = (g.alloc_near() or g.find_cave(0x80)) if sites else 0    # so se achou todos
    if not stub_base:
        state["failed"] = True
        return
    edits, stubs = _plan(spec, sites, stub_base)
    if any(g.read(a, len(o)) != o for a, o, _ in edits) or \
            (stubs and not g.write_code(stub_base, stubs)):
        state["failed"] = True
        return
    done = []
    for addr, orig, new in edits:
        if not g.write_code(addr, new):
            break
        done.append((addr, orig, new))
    state["edits"] = done
    _remember(g, done, path)
    if len(done) != len(edits):
        _patch_off(g, state, path)
        state["failed"] = True


def _patch_off(g, state, path):
    """Devolve os bytes originais (so onde ainda estao os nossos). O desvio fica:
    apagar com o jogo rodando poderia derrubar uma linha que esteja nele."""
    edits = state.get("edits") or _adopt(g, path)
    for addr, orig, new in reversed(edits):
        if g.read(addr, len(new)) == new:
            g.write_code(addr, orig)
    state["edits"] = []
    _remember(g, [], path)


# ------------------------------------------------- velocidade do jogo (speedhack)
# O jogo le o relogio do Windows por um ponteiro do proprio exe (tabela de importacao,
# exe+2E13370 na versao 421810). A opcao troca esse ponteiro por uma rotina numa pagina
# reservada no jogo: ela chama o QueryPerformanceCounter verdadeiro e devolve
#   falso = base_falso + (real - base_real) * velocidade
# com trava entre threads, troca de velocidade sem salto e tempo que nunca volta.
# Ao desligar a velocidade volta a 1.0, mas a rotina fica: devolver o ponteiro original
# faria o relogio pular (para tras, se o jogo estava acelerado).
SPEED_FILE = os.path.join(HERE, "patch_ligado_velocidade.json")
SPEED_DATA, SPEED_ONE = 0x100, 1 << 16             # dados na pagina; velocidade em 16.16
S_ORIG, S_TARGET, S_CUR, S_BREAL, S_BFAKE, S_LAST, S_LOCK = range(0, 0x38, 8)


def _speed_code(stub):
    """Codigo da rotina (x64). Os campos ficam em stub+SPEED_DATA."""
    data = stub + SPEED_DATA
    R = lambda op, field, extra=b"": ("rip", _hex(op), field, extra)   # [rip+campo]
    J = lambda op, label: ("jcc", _hex(op), label)
    L = lambda name: ("label", name)
    B = lambda text: ("raw", _hex(text))
    prog = [
        B("53"), B("48 83 EC 20"), B("48 89 CB"),             # push rbx; sub rsp,20; mov rbx,rcx
        R("FF 15", S_ORIG),                                   # call [orig]
        B("85 C0"), ("jcc32", _hex("0F 84"), "done"),        # test eax,eax; jz done (longe)
        L("spin"), B("B8 01 00 00 00"), R("87 05", S_LOCK),   # mov eax,1; xchg [lock],eax
        B("85 C0"), J("74", "got"), B("F3 90"), J("EB", "spin"),
        L("got"), B("48 8B 0B"),                              # mov rcx,[rbx]  (real)
        R("48 8B 05", S_BREAL), B("48 85 C0"), J("75", "have"),
        R("48 89 0D", S_BREAL), R("48 89 0D", S_BFAKE), R("48 89 0D", S_LAST),
        R("48 8B 05", S_TARGET), R("48 89 05", S_CUR),
        L("have"), B("48 89 C8"),                             # mov rax,rcx
        R("48 2B 05", S_BREAL), R("48 0F AF 05", S_CUR),      # sub rax,[breal]; imul rax,[cur]
        B("48 C1 F8 10"), R("48 03 05", S_BFAKE),             # sar rax,16; add rax,[bfake]
        R("48 8B 15", S_TARGET), R("48 3B 15", S_CUR), J("74", "same"),
        R("48 89 0D", S_BREAL), R("48 89 05", S_BFAKE), R("48 89 15", S_CUR),
        L("same"), R("48 3B 05", S_LAST), J("7D", "ok"), R("48 8B 05", S_LAST),
        L("ok"), R("48 89 05", S_LAST), B("48 89 03"),        # mov [last],rax; mov [rbx],rax
        R("C7 05", S_LOCK, b"\0\0\0\0"),                      # mov dword [lock],0
        B("B8 01 00 00 00"),
        L("done"), B("48 83 C4 20"), B("5B"), B("C3"),
    ]
    size = lambda item: {"raw": lambda: len(item[1]), "rip": lambda: len(item[1]) + 4 + len(item[3]),
                         "jcc": lambda: 2, "jcc32": lambda: 6, "label": lambda: 0}[item[0]]()
    labels, pos = {}, 0
    for item in prog:
        if item[0] == "label":
            labels[item[1]] = pos
        pos += size(item)
    code, pos = b"", 0
    for item in prog:
        pos += size(item)
        if item[0] == "raw":
            code += item[1]
        elif item[0] == "rip":
            code += item[1] + struct.pack("<i", data + item[2] - (stub + pos)) + item[3]
        elif item[0] == "jcc":
            code += item[1] + struct.pack("<b", labels[item[2]] - pos)
        elif item[0] == "jcc32":
            code += item[1] + struct.pack("<i", labels[item[2]] - pos)
    assert len(code) <= SPEED_DATA
    return code + b"\xCC" * (SPEED_DATA - len(code))


def _qpc_address():
    k = ctypes.WinDLL("kernel32")
    k.GetModuleHandleW.restype, k.GetModuleHandleW.argtypes = ctypes.c_void_p, [ctypes.c_wchar_p]
    k.GetProcAddress.restype, k.GetProcAddress.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_char_p]
    return k.GetProcAddress(k.GetModuleHandleW("kernel32"), b"QueryPerformanceCounter") or 0


def _find_pointer(g, value):
    """Endereco, dentro do exe, de um ponteiro de 8 bytes com este valor."""
    needle = struct.pack("<Q", value)
    mbi, addr = t.MBI(), g.base
    while addr < g.base + g.size:
        if not t.k32.VirtualQueryEx(g.h, addr, ctypes.byref(mbi), ctypes.sizeof(mbi)):
            break
        base, size = mbi.BaseAddress or 0, mbi.RegionSize
        if mbi.State == 0x1000 and mbi.Protect in (0x02, 0x04, 0x08):
            raw = g.read(base, size)
            i = raw.find(needle) if raw else -1
            while i >= 0:
                if i % 8 == 0:
                    return base + i
                i = raw.find(needle, i + 1)
        addr = base + size
    return 0


def _speed_install(g, state):
    if not getattr(g, "h", None) or not getattr(g, "base", 0):
        return False
    adopted = _adopt(g, SPEED_FILE)
    if adopted:
        iat, _, new = adopted[0]
        state["edits"], state["stub"] = adopted, struct.unpack("<Q", new)[0]
        return True
    qpc = _qpc_address()
    iat = _find_pointer(g, qpc) if qpc else 0
    stub = t.k32.VirtualAllocEx(g.h, None, 0x1000, 0x3000, 0x40) if iat else 0
    if not stub:
        return False
    data = struct.pack("<QQQ", qpc, SPEED_ONE, SPEED_ONE) + b"\0" * (S_LOCK + 8 - 3 * 8)
    if not g.write(stub, _speed_code(stub) + data):
        return False
    edit = (iat, struct.pack("<Q", qpc), struct.pack("<Q", stub))
    if not g.write_code(iat, edit[2]):
        return False
    state["edits"], state["stub"] = [edit], stub
    _remember(g, [edit], SPEED_FILE)
    return True


def game_speed(g, state):
    speed = state.pop("value", None) or state.get("_speed", 2.0)
    state["_speed"] = speed
    if not state.get("stub"):
        if state.get("failed") or not _speed_install(g, state):
            state["failed"] = True
            return
    target = state["stub"] + SPEED_DATA + S_TARGET
    want = max(1, int(speed * SPEED_ONE))
    if rd(g, target, "int64") != want:
        wr(g, target, "int64", want)


def game_speed_off(g, state):
    """Volta a 1.0 sem tirar a rotina (tirar faria o relogio pular)."""
    stub = state.get("stub")
    if not stub:
        adopted = _adopt(g, SPEED_FILE)
        stub = struct.unpack("<Q", adopted[0][2])[0] if adopted else 0
    if stub:
        wr(g, stub + SPEED_DATA + S_TARGET, "int64", SPEED_ONE)


def _craft_sites(g):
    return _sites(g, CRAFT)


def _craft_plan(sites, stub_base):
    return _plan(CRAFT, sites, stub_base)


def crafting(g, state):
    _patch_on(g, state, CRAFT, PATCH_FILE)


def crafting_off(g, state):
    _patch_off(g, state, PATCH_FILE)


def hbg_rapid_fire(g, state):
    _patch_on(g, state, HBG_RAPID, HBG_FILE)


def hbg_rapid_fire_off(g, state):
    _patch_off(g, state, HBG_FILE)


# Modo deus. A funcao do jogo que grava a vida de um componente (+0x60 maxima, +0x64 atual)
# e a mesma do "Kill Enemies" (Gear2, MonsterHunterWorld.CT). Mas a regra da tabela para
# separar cacador de monstro (+14C) esta invertida no jogo atual (no cacador vale 0).
# Por isso o desvio compara com o endereco da vida do SEU cacador, que o trainer
# anota a cada mudanca de area. O desvio fica no INICIO da funcao: golpes fatais zeram a
# vida por um segundo caminho, depois do ponto que a tabela alterava.
#   inicio: test r8b,r8b / je +1F / maxss xmm1,[...] / ... / movss [rcx+64],xmm0 / ret
GOD_FIND = "F3 0F 5D C1 F3 0F 11 41 64 C3 0F 2F 0D"     # trecho unico dentro da funcao
GOD_BACK = 0x1A                                          # inicio da funcao = trecho - 0x1A
GOD_ENTRY = "45 84 C0 74 1F F3 0F 5F 0D"                 # o que deve haver no inicio
GOD_SLOT = 48                                            # onde fica o endereco do cacador
GOD_NONE = 0xFFFFFFFFFFFFFFFF                            # sem cacador: nunca bate
GOD_FILE = os.path.join(HERE, "patch_ligado_deus.json")


def _god_stub(stub, entry):
    """Desvio: se for a vida do cacador e o valor novo for menor, devolve a vida atual
    sem gravar. Senao refaz o inicio original da funcao e segue nela."""
    code = (b"\x48\xA1" + struct.pack("<Q", stub + GOD_SLOT)      # mov rax,[slot]
            + b"\x48\x39\xC1"                                     # cmp rcx,rax
            + b"\x75\x06"                                         # jne normal
            + b"\x0F\x2F\x49\x64"                                 # comiss xmm1,[rcx+64]
            + b"\x72\x0E"                                         # jb manter
            + b"\x45\x84\xC0"                                     # normal: test r8b,r8b
            + b"\x0F\x84" + struct.pack("<i", entry + 0x24 - (stub + 30))   # je (como o original)
            + _jmp(stub + 30, entry + 5)                          # segue a funcao
            + b"\xF3\x0F\x10\x41\x64"                             # manter: movss xmm0,[rcx+64]
            + b"\xC3")                                            # ret
    return code + b"\xCC" * (GOD_SLOT - len(code)) + struct.pack("<Q", GOD_NONE)


def _god_slot(g, entry):
    """Endereco do campo do cacador, a partir do salto gravado no inicio da funcao."""
    raw = g.read(entry, 5)
    if not raw or raw[0] != 0xE9:
        return 0
    return entry + 5 + struct.unpack("<i", raw[1:])[0] + GOD_SLOT


def god_mode(g, state):
    if not state.get("edits") and not state.get("failed"):
        adopted = _adopt(g, GOD_FILE)
        if adopted:
            state["edits"] = adopted
        else:
            site = g.find_code(GOD_FIND)
            entry = site - GOD_BACK if site else 0
            orig = _hex(GOD_ENTRY)
            stub = (g.alloc_near() or g.find_cave(0x80)) if entry and g.read(entry, len(orig)) == orig else 0
            if not stub or not g.write_code(stub, _god_stub(stub, entry)):
                state["failed"] = True
                return
            edit = (entry, orig[:5], _jmp(entry, stub))
            if not g.write_code(entry, edit[2]):
                state["failed"] = True
                return
            state["edits"] = [edit]
            _remember(g, [edit], GOD_FILE)
        state["slot"] = _god_slot(g, state["edits"][0][0])
    if not state.get("slot"):
        return
    hud = chain(g, EQ, 0x50, 0x7630, 0x0)
    top = rd(g, hud + 0x60, "float") if hud else None
    want = hud if top and 0 < top <= 1000 else GOD_NONE
    if state.get("want") != want and g.write_code(state["slot"], struct.pack("<Q", want)):
        state["want"] = want


def god_mode_off(g, state):
    _patch_off(g, state, GOD_FILE)

def buffs(g, state):
    base = chain(g, EQ, 0x50, 0x7D20, 0x0)
    if state.get("base") != base:
        state.clear()
        state["base"] = base
    if base:
        for off in BUFF_OFFSETS:
            hold(g, base + off, state, off)
    canteen = chain(g, 0x04F87C30, 0x0)
    if canteen:
        hold(g, canteen + 0xE4, state, "refeicao")


# ------------------------------------------------------------------ armas
def long_sword(g, state):
    m = mechanics(g, LONG_SWORD)
    if m:
        wr(g, m + 0x2368, "float", 1.0)     # barra de espirito
        wr(g, m + 0x2370, "int32", 3)       # nivel vermelho
        wr(g, m + 0x2374, "float", 1.0)     # tempo do nivel


def dual_blades(g, state):
    m = mechanics(g, DUAL_BLADES)
    if m:
        wr(g, m + 0x236C, "float", 1.0)


def switch_axe_amped(g, state):
    m = mechanics(g, SWITCH_AXE)
    if m:
        wr(g, m + 0x2360, "float", 100.0)
        hold(g, m + 0x2364, state, "amped")


def switch_axe_charge(g, state):
    m = mechanics(g, SWITCH_AXE)
    if m:
        wr(g, m + 0x2350, "float", 100.0)


def charge_blade(g, state):
    m = mechanics(g, CHARGE_BLADE)
    if m:
        phials = rd(g, m + 0x2374, "int32")
        if phials is not None and 0 <= phials < 5:
            wr(g, m + 0x2374, "int32", 5)


def insect_glaive(g, state):
    m = mechanics(g, INSECT_GLAIVE)
    if m:
        for off in (0x2368, 0x236C, 0x2370):
            hold(g, m + off, state, off)


# ------------------------------------------------------------------ monstros
def large_monsters(g):
    """Objetos dos monstros grandes: os 3 espacos de [exe+5013C50] (monster_data da .CT).
    Lista (espaco, objeto). Antes o trainer achava os monstros pelo nome interno
    ("em\\emNNN") em objeto+0x2A0, mas o nome nem sempre esta la (falhou em 2026-12-16)."""
    root = chain(g, MONSTERS, 0x0)
    found = []
    for slot in MONSTER_SLOTS:
        monster = rd_ptr(g, root + slot) if root else 0
        if monster:
            found.append((slot, monster))
    return found


def monsters(g):
    """Lista (codigo, vida atual, vida maxima, endereco da vida atual)."""
    found = []
    for slot, monster in large_monsters(g):
        hp = rd_ptr(g, monster + MONSTER_HP)
        top = rd(g, hp + 0x60, "float") if hp else None
        current = rd(g, hp + 0x64, "float") if hp else None
        if top and current is not None and 1 < top < 1e7 and 0 <= current <= top:
            mid = rd(g, chain(g, MONSTERS, slot, 0x12278, 0x1D7B8), "int32")
            found.append(("#%s" % mid if mid is not None else "?", current, top, hp + 0x64))
    return found


SMALL_NAME = b"em\\ems"         # nome interno dos pequenos em [obj+0x2A0]+0xC
CREATURE_NEXT, CREATURE_LIMIT = 0x30, 1000


def small_monsters(g):
    """Enderecos da vida atual dos monstros pequenos. Todos os seres do mapa ficam numa
    lista ligada (+0x30 proximo, +0x38 anterior) que comeca em [exe+5013C50]+E58.
    So entram os de nome "em\\ems..." com vida valida (o cacador nao esta na lista)."""
    root = chain(g, MONSTERS, 0x0)
    obj, seen, found = rd_ptr(g, root + MONSTER_SLOTS[0]) if root else 0, set(), []
    while obj and obj not in seen and len(seen) < CREATURE_LIMIT:
        seen.add(obj)
        name = rd_ptr(g, obj + 0x2A0)
        if name and (g.read(name + 0xC, len(SMALL_NAME)) or b"") == SMALL_NAME:
            hp = rd_ptr(g, obj + MONSTER_HP)
            top = rd(g, hp + 0x60, "float") if hp else None
            current = rd(g, hp + 0x64, "float") if hp else None
            if top and current is not None and 1 < top < 1e6 and 0 <= current <= top:
                found.append((current, hp + 0x64))
        obj = rd_ptr(g, obj + CREATURE_NEXT)
    return found


# One Hit Kill so nos golpes do cacador: a funcao de dano exe+1CC5F80 (FUN_DEAL_DAMAGE do
# HunterPie, que a conta como dano do jogador local) recebe o monstro atingido em rcx.
# Briga entre monstros, veneno e o Palico nao passam por ela (testado em 2026-12-16).
# Um desvio no inicio anota cada alvo num anel de 16 numa pagina reservada; o trainer zera
# a vida de quem foi anotado. Inicio: sub rsp,68 / cmp dword [rcx+12280],0F / jne ...
HIT_FIND = "48 83 EC 68 83 B9 80 22 01 00 0F 75 59 8B 84 24 B0 00 00 00"
HIT_LEN, HIT_RING, HIT_STEP = 11, 16, 32
HIT_FILE = os.path.join(HERE, "patch_ligado_golpe.json")
HIT_STUB = {}                   # pid do jogo -> (desvio, pagina): reaproveitados ao religar


def _hit_stub(stub, entry, data, orig):
    """Anota rcx (alvo) em data+10+n*32 e conta em [data]; refaz o inicio e volta."""
    code = (b"\x49\xBB" + struct.pack("<Q", data)   # mov r11,data
            + b"\x49\x8B\x03"                       # mov rax,[r11]
            + b"\x49\x89\xC2"                       # mov r10,rax
            + b"\x41\x83\xE2\x0F"                   # and r10d,15
            + b"\x41\xC1\xE2\x05"                   # shl r10d,5
            + b"\x4D\x01\xDA"                       # add r10,r11
            + b"\x49\x89\x4A\x10"                   # mov [r10+10],rcx
            + b"\x49\xFF\x03"                       # inc qword [r11]
            + orig)                                 # sub rsp,68 / cmp [rcx+12280],0F
    return code + _jmp(stub + len(code), entry + HIT_LEN)


def _hit_data(g, entry):
    """Pagina das anotacoes, lida do desvio para onde o inicio da funcao salta."""
    raw = g.read(entry, 5)
    if not raw or raw[0] != 0xE9:
        return 0
    head = g.read(entry + 5 + struct.unpack("<i", raw[1:])[0], 10)
    return struct.unpack_from("<Q", head, 2)[0] if head and head[:2] == b"\x49\xBB" else 0


def _hit_install(g, state):
    adopted = _adopt(g, HIT_FILE)
    if adopted:
        state["edits"] = adopted
    else:
        entry = g.find_code(HIT_FIND)
        orig = g.read(entry, HIT_LEN) if entry else None
        if not orig:
            state["failed"] = True
            return
        stub, data = HIT_STUB.get(g.pid, (0, 0))
        code = _hit_stub(stub, entry, data, orig) if stub else b""
        if not stub or g.read(stub, len(code)) != code:
            stub = g.alloc_near() or g.find_cave(0x80)
            data = t.k32.VirtualAllocEx(g.h, None, 0x1000, 0x3000, 0x04) if stub else 0
            if not data or not g.write_code(stub, _hit_stub(stub, entry, data, orig)):
                state["failed"] = True
                return
            HIT_STUB[g.pid] = (stub, data)
        edit = (entry, orig, _jmp(entry, stub) + b"\x90" * (HIT_LEN - 5))
        if not g.write_code(entry, edit[2]):
            state["failed"] = True
            return
        state["edits"] = [edit]
        _remember(g, [edit], HIT_FILE)
    state["data"] = _hit_data(g, state["edits"][0][0])
    state["count"] = rd(g, state["data"], "int64") if state["data"] else None


def one_hit_kill(g, state):
    """Zera a vida do monstro (grande ou pequeno) que o cacador acabou de acertar.
    Se o desvio nao puder ser gravado, volta ao jeito antigo (qualquer queda de vida)."""
    if not state.get("edits") and not state.get("failed"):
        _hit_install(g, state)
    data = state.get("data")
    if not data:
        _kill_on_hp_drop(g, state)
        return
    count = rd(g, data, "int64")
    if count is None:
        return
    done = state.get("count")
    done = count if done is None or done > count else done
    for n in range(max(done, count - HIT_RING), count):
        target = rd_ptr(g, data + 0x10 + (n % HIT_RING) * HIT_STEP)
        hp = rd_ptr(g, target + MONSTER_HP) if target else 0
        top = rd(g, hp + 0x60, "float") if hp else None
        current = rd(g, hp + 0x64, "float") if hp else None
        if top and current and 1 < top < 1e7 and 0 < current <= top:
            wr(g, hp + 0x64, "float", 0.0)
    state["count"] = count


def one_hit_kill_off(g, state):
    _patch_off(g, state, HIT_FILE)
    state.pop("data", None)


def _kill_on_hp_drop(g, state):
    """Jeito antigo: quando a vida de um monstro cai (por qualquer motivo), zera o resto."""
    now = time.time()
    small = state.get("small", [])
    if now >= state.get("next_small", 0):      # a lista dos pequenos e longa: 2x por segundo
        state["next_small"], small = now + 0.5, [a for _, a in small_monsters(g)]
        state["small"] = small
    last, seen = state.get("hp", {}), {}
    for addr in [m[3] for m in monsters(g)] + small:
        current = rd(g, addr, "float")
        if current is None:
            continue
        before = last.get(addr)
        if before is not None and 0 < current < before and wr(g, addr, "float", 0.0):
            current = 0.0
        seen[addr] = current
    state["hp"] = seen


def _on_monster_hit(g, state, react):
    """Chama react(vida antes, vida agora, vida maxima) quando um monstro
    perde vida, e grava a nova vida se react devolver um numero."""
    seen = {}
    for _, current, top, addr in monsters(g):
        before = state.get(addr)
        if before is not None and 0 < current < before:
            new = react(before, current, top)
            if new is not None and 1.0 <= new < current:
                wr(g, addr, "float", new)
                current = new
        seen[addr] = current
    state.clear()
    state.update(seen)


def damage_multiplier(g, state):
    factor = state.pop("value", None) or state.pop("_factor", 2.0)
    _on_monster_hit(g, state, lambda before, now, top: max(now - (before - now) * (factor - 1), 1.0))
    state["_factor"] = factor


def easy_capture(g, state):
    """No primeiro golpe, deixa o monstro com 12% da vida (faixa de captura)."""
    _on_monster_hit(g, state, lambda before, now, top: top * 0.12 if now > top * 0.12 else None)


def monster_parts(g):
    """Enderecos da vida das partes comuns (nao inclui cauda cortavel)."""
    found = []
    for _, monster in large_monsters(g):
        parts = rd_ptr(g, monster + 0x1D058)
        if not parts:
            continue
        for k in range(16):
            entry = parts + 0x40 + 0x1F8 * k
            top = rd(g, entry + 0xC, "float")
            current = rd(g, entry + 0x10, "float")
            if not top or not 1 <= top < 1e6 or current is None or not 0 <= current <= top:
                break   # acabou a lista de partes
            found.append((entry + 0x10, current))
    return found


def break_parts(g, state):
    for addr, current in monster_parts(g):
        if current > 1:
            wr(g, addr, "float", 1.0)


def defense_multiplier(g, state):
    factor = state.pop("value", None) or state.get("_factor", 2.0)
    state["_factor"] = factor
    hud = chain(g, EQ, 0x50, 0x7630, 0x0)
    top = rd(g, hud + 0x60, "float") if hud else None
    now = rd(g, hud + 0x64, "float") if hud else None
    if not top or now is None or not 0 < top <= 1000:
        state.pop("last", None)
        return
    before = state.get("last")
    if before is not None and 0 < now < before:
        now = min(now + (before - now) * (1 - 1 / factor), top)
        wr(g, hud + 0x64, "float", now)
    state["last"] = now


# ------------------------------------------------------------------ save
def save_header(g):
    first = chain(g, 0x05013950, 0xA8)
    if not first:
        return None
    slot = rd(g, first + 0x44, "int32")
    start = rd_ptr(g, first)
    if slot is None or not 0 <= slot <= 2 or not start:
        return None
    header = start + 0x26CC00 * slot
    rank = rd(g, header + 0x90, "int16")
    return header if rank and 0 < rank <= 999 else None


def set_currency(g, offset, value, limit):
    header = save_header(g)
    if header is None or not 0 <= value <= limit:
        return False
    current = rd(g, header + offset, "int32")
    if current is None or not 0 <= current <= MAX_ZENNY:
        return False
    return wr(g, header + offset, "int32", value)


# bau: (deslocamento no save, posicoes). Cada posicao ocupa 16 bytes:
# [tabela da classe 8][item 4][quantidade 4]; o deslocamento aponta para o item.
ITEM_BOX = ((0x38A10, 200), (0x39690, 200), (0x3A310, 1250))  # itens, municao, materiais
MAX_ITEMS = 9999


def set_item_box(g, value):
    """Aumenta para `value` os itens que o bau ja tem. Devolve quantos mudaram,
    ou None se a lista nao tiver o formato esperado (ai nada e escrito)."""
    header = save_header(g)
    if header is None or not 1 <= value <= MAX_ITEMS:
        return None
    mark, targets = None, []
    for offset, count in ITEM_BOX:
        raw = g.read(header + offset - 8, count * 16)
        if raw is None or len(raw) != count * 16:
            return None
        for k in range(count):
            vtable, item, qty = struct.unpack_from("<Qii", raw, 16 * k)
            mark = mark or vtable
            if vtable != mark or not (0 <= item < 4000 and 0 <= qty <= MAX_ITEMS):
                return None
            if item and 0 < qty < value:
                targets.append(header + offset + 16 * k + 4)
    for addr in targets:
        wr(g, addr, "int32", value)
    return len(targets)


MONSTER_XP_GAIN, MONSTER_XP_MAX = 20_000, 1_000_000


def _multiply_monster_xp(g, state, factor):
    """Multiplica os pontos de pesquisa que cada monstro ganha. O nivel e o jogo que sobe."""
    found = _research(g)
    if not found:
        state.pop("monsters", None)
        return
    base, _, xps = found
    before, now = state.get("monsters"), list(xps)
    if before and before[0] == base:
        gains = [new - old for old, new in zip(before[1], xps)]
        # ponto que diminui ou salto enorme: e outro save, so recomeca a contagem
        if all(0 <= gain < MONSTER_XP_GAIN for gain in gains):
            for k, gain in enumerate(gains):
                total = min(xps[k] + gain * (factor - 1), MONSTER_XP_MAX)
                if total > xps[k] and wr(g, base + RESEARCH_XP + 4 * k, "float", total):
                    now[k] = rd(g, base + RESEARCH_XP + 4 * k, "float") or total
    state["monsters"] = (base, now)


def research_multiplier(g, state):
    """Pontos de pesquisa para gastar e pontos de pesquisa de cada monstro."""
    factor = state.pop("value", None) or state.get("_factor", 2.0)
    state["_factor"] = factor
    _multiply_monster_xp(g, state, factor)
    header = save_header(g)
    now = rd(g, header + 0x98, "int32") if header else None
    # o jogo aceita mais de 9.999.999 pontos; o limite aqui e so de seguranca
    if now is None or not 0 <= now <= MAX_ZENNY:
        state.pop("last", None)
        return
    before = state.get("last")
    if before is not None and 0 < now - before < 1_000_000:
        now = min(now + int((now - before) * (factor - 1)), MAX_ZENNY)
        wr(g, header + 0x98, "int32", now)
    state["last"] = now


NAME_OFFSET, NAME_SIZE = 0x50, 32
# ficha do Amigato no save: nome, experiencia e nivel (achados pelo nome dele)
PALICO, PALICO_XP, PALICO_LEVEL = 0x10261C, 0x10261C + 0x40, 0x10261C + 0x94
PALICO_MAX_LEVEL, PALICO_MAX_XP = 50, 297_750


def _read_text(g, offset):
    header = save_header(g)
    raw = g.read(header + offset, NAME_SIZE) if header else None
    if not raw or raw[0] == 0:
        return None
    return raw.split(b"\0")[0].decode("utf-8", "replace")


def _write_text(g, offset, text):
    header = save_header(g)
    text = text.strip()
    data = text.encode("utf-8")
    if header is None or not text or len(text) > 16 or len(data) >= NAME_SIZE:
        return False
    if _read_text(g, offset) is None:
        return False
    return g.write(header + offset, data.ljust(NAME_SIZE, b"\0"))


def palico_found(g):
    """A ficha so e usada se o nome existir e o nivel fizer sentido."""
    header = save_header(g)
    level = rd(g, header + PALICO_LEVEL, "int32") if header else None
    return header is not None and _read_text(g, PALICO) is not None and \
        level is not None and 1 <= level <= PALICO_MAX_LEVEL


# Monstros grandes da cacada: [[exe+5013C50]+E58/EA8/EF8] (da .CT). Achado por comparacao:
# +0x1EA80 sao bits; 0x30 aparece quando o "?" some do mapa (48 = descoberto, 49 depois de lutar).
MONSTERS, MONSTER_SLOTS, MONSTER_HP = 0x05013C50, (0xE58, 0xEA8, 0xEF8), 0x7670
MONSTER_FOUND, FOUND_BITS = 0x1EA80, 0x30


SCOUTFLY_BUFF, SCOUTFLY_TIME = 0x94, 180.0   # buffs+0x94 "Scoutfly Power Up" (da .CT)


def scoutfly_power_up(g, state):
    """Mantem o efeito Scoutfly Power Up ligado: tira o "?" dos monstros no mapa.
    Testado no jogo: os monstros continuam "nao vistos" (+0x1EA80 = 0), so o mapa revela."""
    base = chain(g, EQ, 0x50, 0x7D20, 0x0)
    addr = base + SCOUTFLY_BUFF if base else 0
    value = rd(g, addr, "float")
    if value is not None and 0 <= value < SCOUTFLY_TIME - 30:
        wr(g, addr, "float", SCOUTFLY_TIME)


def scoutfly_power_up_off(g, state):
    """Ao desligar, acaba com o efeito na hora (senao ele ficava ate 3 min)."""
    base = chain(g, EQ, 0x50, 0x7D20, 0x0)
    addr = base + SCOUTFLY_BUFF if base else 0
    value = rd(g, addr, "float")
    if value is not None and 0 < value <= SCOUTFLY_TIME:
        wr(g, addr, "float", 0.0)


def reveal_monsters(g, state):
    """NAO USAR: marcar +0x1EA80 nao revela o mapa e bloqueia a descoberta normal."""
    for slot in MONSTER_SLOTS:
        obj = rd_ptr(g, chain(g, MONSTERS, slot))
        hp = rd_ptr(g, obj + MONSTER_HP) if obj else 0
        top = rd(g, hp + 0x60, "float") if hp else None
        if top is None or not 100 <= top < 1e6:
            continue                    # vaga vazia ou formato estranho
        flags = rd(g, obj + MONSTER_FOUND, "int32")
        if flags is None or not 0 <= flags < 0x100 or flags & FOUND_BITS == FOUND_BITS:
            continue
        wr(g, obj + MONSTER_FOUND, "int32", flags | FOUND_BITS)


# Amigato em campo: [[exe+500EC40]+0x38] (o mesmo objeto tambem sai de exe+4F9FA18).
# Achado por comparacao: +0x8C88 fica em 0 com a engenhoca pronta e conta ~205s para baixo depois do uso.
OTOMO_PTR, OTOMO_SLOT, OTOMO_VTABLE = 0x0500EC40, 0x38, 0x1434A14F8
OTOMO_NAME, GADGET_COOLDOWN = 0x7FFC, 0x8C88


def palico_gadget_cooldown(g, state):
    """Zera a recarga da engenhoca do Amigato em campo (so memoria, nao mexe no save)."""
    slot = chain(g, OTOMO_PTR, OTOMO_SLOT)
    obj = rd_ptr(g, slot)
    if not obj or rd_ptr(g, obj) != OTOMO_VTABLE:
        return                      # sem Amigato em campo (vila, menu, carregando)
    name = read_palico_name(g)
    raw = g.read(obj + OTOMO_NAME, NAME_SIZE)
    if not name or not raw or raw.split(b"\0")[0] != name.encode("utf-8"):
        return
    value = rd(g, obj + GADGET_COOLDOWN, "float")
    if value is not None and 0 < value < 1000:
        wr(g, obj + GADGET_COOLDOWN, "float", 0.0)


def read_name(g):
    return _read_text(g, NAME_OFFSET)


def set_name(g, name):
    """Troca o nome do cacador. Ate 16 letras."""
    return _write_text(g, NAME_OFFSET, name)


def read_palico_name(g):
    return _read_text(g, PALICO) if palico_found(g) else None


def set_palico_name(g, name):
    return palico_found(g) and _write_text(g, PALICO, name)


def max_palico_level(g, state):
    if not palico_found(g):
        return
    header = save_header(g)
    if rd(g, header + PALICO_LEVEL, "int32") < PALICO_MAX_LEVEL:
        wr(g, header + PALICO_LEVEL, "int32", PALICO_MAX_LEVEL)
    xp = rd(g, header + PALICO_XP, "int32")
    if xp is not None and 0 <= xp < PALICO_MAX_XP:
        wr(g, header + PALICO_XP, "int32", PALICO_MAX_XP)


# bolsa no save: 24 itens + 16 municoes, mesmo formato do bau
POUCH, POUCH_SLOTS = 0x38080, 40


def infinite_pouch(g, state):
    """Devolve a quantidade de um item da bolsa quando ela diminui."""
    header = save_header(g)
    raw = g.read(header + POUCH, POUCH_SLOTS * 16) if header else None
    if not raw or len(raw) != POUCH_SLOTS * 16:
        return
    mark = struct.unpack_from("<Q", raw, 0)[0]
    if not g.base <= mark < g.base + g.size:
        return
    entries = [struct.unpack_from("<Qii", raw, 16 * k) for k in range(POUCH_SLOTS)]
    if any(vt != mark or not 0 <= item < 4000 or not 0 <= qty <= 9999
           for vt, item, qty in entries):
        return
    for k, (_, item, qty) in enumerate(entries):
        known = state.get(k)
        if not item or not qty:
            state.pop(k, None)
        elif known is None or known[0] != item or qty > known[1]:
            state[k] = (item, qty)
        elif qty < known[1]:
            wr(g, header + POUCH + 16 * k + 12, "int32", known[1])


def infinite_slinger(g, state):
    """Municao do estilingue: quantidade em +0x7E20 e maximo em +0x7E28 do cacador."""
    addr = chain(g, EQ, 0x50, 0x7E20)
    count = rd(g, addr, "int32")
    top = rd(g, addr + 8, "int32") if addr else None
    if count is not None and top and 1 <= top <= 99 and 0 <= count < top:
        wr(g, addr, "int32", top)


LUCKY_VOUCHERS, MAX_VOUCHERS = 0x269154, 5


def lucky_vouchers(g, state):
    header = save_header(g)
    if header is None:
        return
    # logo depois do contador vem um ponteiro para o proprio jogo; se nao estiver
    # la, o formato nao e o esperado e nada e escrito
    mark = rd_ptr(g, header + LUCKY_VOUCHERS + 4)
    count = rd(g, header + LUCKY_VOUCHERS, "int32")
    if g.base <= mark < g.base + g.size and count is not None and 0 <= count < MAX_VOUCHERS:
        wr(g, header + LUCKY_VOUCHERS, "int32", MAX_VOUCHERS)


# ------------------------------------------------- recompensas da tela de premios
# Lista achada no jogo (Recompensas especiais da Expedicao): vagas de 40 bytes
# [tipo exe+347E8B0][marca de item exe+2F206B0][codigo int32][quantidade int32]...
# 40 bytes antes da 1a vaga: (1, 40, ?, ?, capacidade). Nenhum ponteiro fixo leva ate
# ela, entao e procurada nos blocos pequenos de memoria (~1 s, numa thread).
REWARD_VT, REWARD_ITEM = 0x347E8B0, 0x2F206B0
REWARD_SIZE, REWARD_MULT, REWARD_MAX = 40, 10, 999
REWARD_BLOCK = 0x40000          # a lista fica num bloco de 0x30000 bytes
REWARD_RESCAN = 3               # s entre buscas: a lista so existe com a tela aberta


def _reward_mark(g):
    return struct.pack("<QQ", g.base + REWARD_VT, g.base + REWARD_ITEM)


def _reward_list(g, addr):
    """(endereco, capacidade) se `addr` for o comeco de uma lista de recompensas."""
    head = g.read(addr - REWARD_SIZE, REWARD_SIZE + 16) if addr else None
    if not head or head[REWARD_SIZE:] != _reward_mark(g):
        return None
    step, count = struct.unpack_from("<i", head, 4)[0], struct.unpack_from("<i", head, 16)[0]
    return (addr, count) if step == REWARD_SIZE and 1 <= count <= 4096 else None


def _reward_scan(g, state):
    found = []
    try:
        mark, mbi, addr = _reward_mark(g), t.MBI(), 0x10000
        while addr < 0x7FFFFFFF0000:
            if not t.k32.VirtualQueryEx(g.h, addr, ctypes.byref(mbi), ctypes.sizeof(mbi)):
                break
            base, size = mbi.BaseAddress or 0, mbi.RegionSize
            if mbi.State == 0x1000 and mbi.Protect == 0x04 and mbi.Type == 0x20000 and size <= REWARD_BLOCK:
                raw = g.read(base, size)
                i = raw.find(mark) if raw else -1
                while i >= 0:
                    if _reward_list(g, base + i):
                        found.append(base + i)
                    i = raw.find(mark, i + REWARD_SIZE)
            addr = base + size
    except Exception:
        found = []
    finally:
        state["lists"] = found
        state["scanning"] = False


# Tabelas de sorteio ("quest\rem\remData_N"): tipo exe+324C7C8 e, 0x14 bytes depois,
# 16 codigos int32, 16 quantidades (byte) e 16 chances (byte). Ficam todas num bloco
# de memoria de 4 MB; a 1a procura le so os blocos desse tamanho (~1 s, numa thread).
REM_VT, REM_TABLE, REM_ROWS = 0x324C7C8, 0x14, 16
REM_ARENA = {}                  # pid do jogo -> bloco das tabelas (vale ate fechar o jogo)


REM_BLOCK = 0x400000            # o bloco das tabelas e um dos ~80 blocos de 4 MB do jogo


def _rem_regions(g):
    """[(base, tamanho, bloco)] das regioes de leitura e escrita do jogo."""
    regions, mbi, addr = [], t.MBI(), 0x10000
    while addr < 0x7FFFFFFF0000:
        if not t.k32.VirtualQueryEx(g.h, addr, ctypes.byref(mbi), ctypes.sizeof(mbi)):
            break
        base, size = mbi.BaseAddress or 0, mbi.RegionSize
        if mbi.State == 0x1000 and mbi.Protect == 0x04 and size < 0x40000000:
            regions.append((base, size, mbi.AllocationBase or 0))
        addr = base + size
    return regions


def _rem_scan(g, state):
    """Le as tabelas de sorteio. Ordem: o bloco ja conhecido; senao os blocos de 4 MB
    (menos de 1 s); so se nada aparecer, toda a memoria (~30 s)."""
    tables = []
    try:
        vt = struct.pack("<Q", g.base + REM_VT)
        regions = _rem_regions(g)
        arena = REM_ARENA.get(g.pid)
        passes = [[r for r in regions if r[2] == arena]] if arena else []
        passes.append([r for r in regions if r[0] == r[2] and r[1] == REM_BLOCK])
        passes.append(regions)
        if state.get("full"):
            passes = [regions]
        for regs in passes:
            bases = set()
            for base, size, alloc in regs:
                raw = g.read(base, size)
                i = raw.find(vt) if raw else -1
                while i >= 0:
                    rows = _rem_rows(raw, i + REM_TABLE)
                    if rows:
                        tables.append(rows)
                        bases.add(alloc)
                    i = raw.find(vt, i + 8)
            if tables:
                if len(bases) == 1:
                    REM_ARENA[g.pid] = bases.pop()
                break
    except Exception:
        tables = []
    finally:
        state["tables"] = tables
        state["scanning"] = False


def _rem_rows(raw, at):
    """[(codigo, quantidade)] de uma tabela de sorteio, ou None se nao parecer uma."""
    if at + REM_ROWS * 6 > len(raw):
        return None
    ids = struct.unpack_from("<%di" % REM_ROWS, raw, at)
    qty = raw[at + 4 * REM_ROWS:at + 5 * REM_ROWS]
    pct = raw[at + 5 * REM_ROWS:at + 6 * REM_ROWS]
    used = [k for k in range(REM_ROWS) if ids[k]]
    if not used or any(not 0 < ids[k] < 5000 or not 1 <= qty[k] <= 99 for k in used):
        return None
    if not 90 <= sum(pct[k] for k in used) <= 110:
        return None
    return [(ids[k], qty[k]) for k in used]


def _best_tables(tables, present):
    """Para cada item da tela, as tabelas que mais batem com o que saiu (codigos e
    quantidades). Assim uma pedra comum nao puxa a tabela de outro monstro."""
    ids = {item for item, _ in present}
    chosen = []
    for item in ids:
        best, picks = None, []
        for rows in tables:
            if any(i == item for i, _ in rows):
                score = (len(ids & {i for i, _ in rows}), len(present & set(rows)))
                if best is None or score > best:
                    best, picks = score, [rows]
                elif score == best:
                    picks.append(rows)
        for rows in picks:
            if rows not in chosen:
                chosen.append(rows)
    # as outras tabelas do mesmo monstro (partes quebradas, captura, itens raros como
    # a joia): mais da metade dos itens dela ja esta na tela. Tabelas de outras missoes
    # que so dividem uma pedra ou esfera ficam de fora.
    for rows in tables:
        shared = len(ids & {i for i, _ in rows})
        if shared >= 2 and shared * 2 > len(rows) and rows not in chosen:
            chosen.append(rows)
    return chosen


def all_rewards(g, state):
    """Na tela de recompensas, coloca nas vagas vazias todo item das tabelas de sorteio
    usadas que nao saiu. Itens ja vistos na tela (mesmo depois de pegos) nao voltam."""
    now = time.time()
    if now < state.get("next", 0) or state.get("scanning"):
        return
    state["next"] = now + 0.5
    rem = state.setdefault("rem", {})
    if "tables" not in rem:
        rem["scanning"] = state["scanning"] = True
        threading.Thread(target=lambda: (_rem_scan(g, rem), state.update(scanning=False)),
                         daemon=True).start()
        return
    lists = state.setdefault("lists", {})
    found = [x for x in map(lambda a: _reward_list(g, a), lists.get("lists", ())) if x]
    if not found:
        if not lists.get("scanning") and now >= lists.get("next_scan", 0):
            lists["scanning"], lists["next_scan"] = True, now + REWARD_RESCAN
            threading.Thread(target=_reward_scan, args=(g, lists), daemon=True).start()
        return
    seen = state.setdefault("seen", {})
    screens = []
    for addr, count in found:
        raw = g.read(addr, count * REWARD_SIZE)
        if raw:
            screens.append((addr, raw, count))
    if not any(struct.unpack_from("<i", raw, k * REWARD_SIZE + 16)[0] > 0
               for _, raw, count in screens for k in range(count)):
        state.pop("reread", None)                # todas vazias: a proxima tela e outra
        state.pop("tried_full", None)
        rem.pop("full", None)
    for addr, raw, count in screens:
        slots = [struct.unpack_from("<ii", raw, k * REWARD_SIZE + 16) for k in range(count)]
        present = {(i, q) for i, q in slots if i > 0 and q > 0}
        if not present:
            seen.pop(addr, None)
            continue
        if addr not in seen and not state.get("reread"):
            # tela nova: rele as tabelas antes (a missao pode ter carregado outras)
            state["reread"] = True
            rem.pop("tables", None)
            return
        known = seen.setdefault(addr, set())
        known |= {i for i, _ in present}
        empty = [k for k, (i, _) in enumerate(slots) if i <= 0]
        chosen = _best_tables(rem["tables"], present)
        if not chosen and not state.get("tried_full"):
            # nenhuma tabela dos blocos de 4 MB bate com a tela: procura em toda a memoria
            state["tried_full"], rem["full"] = True, True
            rem.pop("tables", None)
            return
        for rows in chosen:
            template = next((k for k, (i, _) in enumerate(slots) if i in {r for r, _ in rows}), None)
            for item, qty in rows:
                if item in known or not empty or template is None:
                    continue
                slot = bytearray(raw[template * REWARD_SIZE:(template + 1) * REWARD_SIZE])
                struct.pack_into("<ii", slot, 16, item, qty)
                k = empty.pop(0)
                if g.write(addr + k * REWARD_SIZE, bytes(slot)):
                    known.add(item)


def reward_bonus(g, state):
    """Multiplica por 10 cada item que aparece na tela de recompensas (uma vez por item).
    Ligar na tela de premios, antes de pegar os itens."""
    now = time.time()
    if now < state.get("next", 0):
        return
    state["next"] = now + 0.5
    lists = [x for x in map(lambda a: _reward_list(g, a), state.get("lists", ())) if x]
    if not lists:
        if not state.get("scanning") and now >= state.get("next_scan", 0):
            state["scanning"], state["next_scan"] = True, now + REWARD_RESCAN
            threading.Thread(target=_reward_scan, args=(g, state), daemon=True).start()
        return
    done = state.setdefault("done", {})
    for addr, count in lists:
        raw = g.read(addr, count * REWARD_SIZE)
        if not raw:
            continue
        for k in range(count):
            slot = addr + k * REWARD_SIZE
            item, qty = struct.unpack_from("<ii", raw, k * REWARD_SIZE + 16)
            if item <= 0 or qty <= 0:
                done.pop(slot, None)
            elif done.get(slot) != (item, qty) and qty < REWARD_MAX:
                new = min(qty * REWARD_MULT, REWARD_MAX)
                if wr(g, slot + 20, "int32", new):
                    done[slot] = (item, new)


# ------------------------------------------------- vindos da tabela .CT (so dados)
HR, HR_XP, MR, MR_XP, MAX_RANK = 0x90, 0x9C, 0xD4, 0xD8, 999
MAX_XP = 99_999_999


def read_rank(g, offset):
    header = save_header(g)
    value = rd(g, header + offset, "int32") if header else None
    return value if value is not None and 1 <= value <= MAX_RANK else None


def set_rank(g, offset, value):
    """Troca o Rank de Caçador (0x90) ou de Mestre (0xD4). De 1 a 999."""
    if not 1 <= value <= MAX_RANK or read_rank(g, offset) is None:
        return False
    return wr(g, save_header(g) + offset, "int32", value)


def _xp_multiplier(g, state, offset):
    factor = state.pop("value", None) or state.get("_factor", 2.0)
    state["_factor"] = factor
    header = save_header(g)
    now = rd(g, header + offset, "int32") if header else None
    if now is None or not 0 <= now <= MAX_XP:
        state.pop("last", None)
        return
    before = state.get("last")
    if before is not None and 0 < now - before < 1_000_000:
        now = min(now + int((now - before) * (factor - 1)), MAX_XP)
        wr(g, header + offset, "int32", now)
    state["last"] = now


def hunter_xp_multiplier(g, state):
    _xp_multiplier(g, state, HR_XP)


def master_xp_multiplier(g, state):
    _xp_multiplier(g, state, MR_XP)


# Terras Guia: pontos das 6 regioes, nivel liberado de cada uma (1 a 7) e o total maximo.
GL_POINTS, GL_UNLOCKED, GL_TOTAL, GL_MAX_POINTS = 0x269B30, 0x269C10, 0x269B50, 65000


def guiding_lands(g, state):
    header = save_header(g)
    if header is None or rd(g, header + GL_TOTAL, "int32") != 6 * GL_MAX_POINTS:
        return
    unlocked = g.read(header + GL_UNLOCKED, 6)
    for k in range(6):
        addr = header + GL_POINTS + 4 * k
        value = rd(g, addr, "int32")
        if unlocked and unlocked[k] == 7 and value is not None and 0 <= value < GL_MAX_POINTS:
            wr(g, addr, "int32", GL_MAX_POINTS)


# Iscas das Terras Guia: 3 monstros (+0x269BE0), regioes (+0x269BEC) e niveis (+0x269BF8).
# Conferido com o jogo: Legiana(32)/Coral(2)/4, Rajang(91)/Floresta(0)/6, Rathalos Prateado(89)/Vulcanico(4)/7.
GL_LURES, GL_LURE_REGIONS, GL_LURE_LEVELS = 0x269BE0, 0x269BEC, 0x269BF8


def guiding_lands_lures(g, state):
    """Sobe o nivel das iscas para 7, so se a regiao da isca ja estiver no nivel 7."""
    header = save_header(g)
    if header is None:
        return
    raw = g.read(header + GL_LURES, 36)
    unlocked = g.read(header + GL_UNLOCKED, 6)
    if not raw or not unlocked:
        return
    values = struct.unpack("<9i", raw)
    monsters, regions, levels = values[0:3], values[3:6], values[6:9]
    for k in range(3):
        if not 0 <= monsters[k] < 128 or not 0 <= regions[k] < 6 or not 1 <= levels[k] <= 7:
            continue        # isca vazia ou formato estranho
        if levels[k] < 7 and unlocked[regions[k]] == 7:
            wr(g, header + GL_LURE_LEVELS + 4 * k, "int32", 7)


# Vales de edicao: marcas de "vale usado" no bloco geral do save ([exe+5013950]).
# A opcao lembra o valor de cada marca ao ligar e o devolve se o jogo mudar
# (ou seja, quando um vale e usado, ele volta).
HUNTER_VOUCHERS = ((0x520, "int32"), (0x3AAC, "uint8"), (0x3A68, "uint8"),
                   (0x3A69, "uint8"), (0x3A6A, "uint8"))
PALICO_VOUCHERS = ((0x3AA3, "uint8"), (0x3AB8, "int32"))


def _keep_flags(g, state, flags):
    if save_header(g) is None:      # personagem nao carregado
        return
    root = rd_ptr(g, g.base + 0x05013950)
    for off, typ in flags:
        value = rd(g, root + off, typ) if root else None
        if value is None or not 0 <= value <= 1:
            continue
        first = state.setdefault(off, value)
        if value != first:
            wr(g, root + off, typ, first)


def hunter_edit_vouchers(g, state):
    _keep_flags(g, state, HUNTER_VOUCHERS)


def palico_edit_vouchers(g, state):
    _keep_flags(g, state, PALICO_VOUCHERS)


GREAT_SWORD = 0


def great_sword(g, state):
    """Quando a carga comeca (nivel 1 ou 2), pula para o nivel 3."""
    m = mechanics(g, GREAT_SWORD)
    level = rd(g, m + 0x2358, "int32") if m else None
    if level in (1, 2):
        wr(g, m + 0x2358, "int32", 3)


def frostcraft(g, state):
    base = chain(g, EQ, 0x50, 0x7D20, 0x0)
    if state.get("base") != base:
        state.clear()
        state["base"] = base
    if base:
        hold(g, base + 0x77C, state, "corpo")
        hold(g, base + 0x788, state, "distancia")


# Coleta: tabela de pontos de coleta ([[exe+5012240]+C8]). Cada ponto tem
# [tabela da classe 8][vezes min 1][vezes max 1]... O afloramento vem com 3.
GATHER_TIMES, GATHER_ENTRIES = 50, 0x30


def _gather_points(g):
    table = chain(g, 0x05012240, 0xC8, 0x0)
    raw = g.read(table, GATHER_ENTRIES * 8) if table else None
    found, mark = [], None
    for p in struct.unpack("<%dQ" % GATHER_ENTRIES, raw) if raw else ():
        head = g.read(p, 10) if p else None
        if not head:
            continue
        vtable = struct.unpack_from("<Q", head)[0]
        mark = mark or vtable
        if vtable != mark or not g.base <= vtable < g.base + g.size:
            return []
        found.append((p + 8, head[8], head[9]))
    return found


def gathering(g, state):
    if "orig" not in state:
        state["orig"] = {addr: (lo, hi) for addr, lo, hi in _gather_points(g)
                         if 1 <= lo <= hi <= 10}
    for addr, (lo, hi) in state["orig"].items():
        cur = g.read(addr, 2)
        if cur and cur != bytes((GATHER_TIMES, GATHER_TIMES)) and cur == bytes((lo, hi)):
            g.write(addr, bytes((GATHER_TIMES, GATHER_TIMES)))


def gathering_off(g, state):
    for addr, (lo, hi) in state.get("orig", {}).items():
        if g.read(addr, 2) == bytes((GATHER_TIMES, GATHER_TIMES)):
            g.write(addr, bytes((lo, hi)))


# Engenhocas do Amigato: XP de 6 engenhocas logo apos a XP do Amigato.
# No save do usuario todas estao no nivel 15 com 4400 a 7400; 7400 e nivel 15 com certeza.
GADGETS, GADGET_COUNT, GADGET_MAX_XP = 0x102660, 6, 7400


def palico_gadgets(g, state):
    if not palico_found(g):
        return
    header = save_header(g)
    for k in range(GADGET_COUNT):
        addr = header + GADGETS + 4 * k
        value = rd(g, addr, "int32")
        if value is not None and 0 <= value < GADGET_MAX_XP:
            wr(g, addr, "int32", GADGET_MAX_XP)


# Pesquisa de monstros (cartao de guilda): nivel em +0x1200 + 4*monstro.
# O teto muda de monstro para monstro (numero de estrelas na tela de pesquisa).
# So mexemos nos que tem teto conferido no jogo: Iceborne (Tigrex = 61 em diante) = 4,
# e os da lista abaixo. Os outros ficam como estao.
RESEARCH, RESEARCH_XP, RESEARCH_LEVEL, ICEBORNE_FIRST = 0xF4EA8, 0x1000, 0x1200, 61
# conferidos nas imagens da tela de pesquisa (indice: teto)
RESEARCH_CAPS = {10: 7, 11: 7, 13: 7,   # Rathian Rosa, Rathalos Celeste, Diablos Negro
                 16: 7, 17: 7, 18: 7,   # Kushala, Lunastra, Teostra
                 19: 7, 20: 4, 25: 4,   # Lavasioth, Deviljho, Nergigante
                 22: 7, 37: 7, 39: 4,   # Uragaan, Dodogama, Bazelgeuse
                 33: 9, 36: 4, 14: 9,   # Great Girros, Vaal Hazak, Kirin
                 38: 7, 23: 4}          # Kulve Taroth, Leshen
# as estrelas roxas (Rank Mestre) podem aparecer so depois: o Lavasioth mostrava 4
# estrelas no nivel 3 e passou a mostrar 7
# chegaram a 9 so jogando (save de 2026-12-19); 9 e o maior nivel da tela (3 x 3 estrelas)
RESEARCH_CAPS.update(dict.fromkeys(
    (0, 1, 7, 9, 12, 21, 24, 27, 28, 29, 30, 31, 32, 34, 35), 9))
# sem teto conferido (ficam como estao): Zorah Magdaros 4, Behemoth 15,
# Xeno'jiiva 26, Leshen Anciao 51


def research_cap(index):
    return 4 if index >= ICEBORNE_FIRST else RESEARCH_CAPS.get(index)


def _research(g):
    """(endereco, niveis, pontos) dos 128 monstros, ou None se o formato nao bater."""
    header = save_header(g)
    if header is None:
        return None
    base = header + RESEARCH
    levels = g.read(base + RESEARCH_LEVEL, 128 * 4)
    xps = g.read(base + RESEARCH_XP, 128 * 4)
    if not levels or not xps:
        return None
    levels, xps = struct.unpack("<128i", levels), struct.unpack("<128f", xps)
    if any(not 0 <= lv <= 9 for lv in levels) or any(not 0 <= xp < 1e7 for xp in xps):
        return None
    return base, levels, xps


def monster_research(g, state):
    """Pesquisa no maximo para todos os monstros que ja tem alguma (os pequenos tem 0)."""
    found = _research(g)
    if not found:
        return
    base, levels, xps = found
    for k, (lv, xp) in enumerate(zip(levels, xps)):
        cap = research_cap(k)
        if cap and (lv > 0 or xp > 0) and lv < cap:
            wr(g, base + RESEARCH_LEVEL + 4 * k, "int32", cap)


# Investigacoes: lista no save a partir de +0x105028, um registro a cada 0x48 bytes:
# [tabela da classe 8][? 4][? 4][tentativas restantes 4]...[mapa 1][rank 1]..[3 monstros 4 cada]
INVEST, INVEST_SIZE, INVEST_MAX = 0x105028, 0x48, 500


def infinite_investigations(g, state):
    """Devolve a tentativa quando o numero de tentativas de uma investigacao cai."""
    header = save_header(g)
    raw = g.read(header + INVEST, INVEST_MAX * INVEST_SIZE) if header else None
    if not raw:
        return
    mark = struct.unpack_from("<Q", raw, 0)[0]
    if not g.base <= mark < g.base + g.size:
        return
    seen = {}
    for k in range(INVEST_MAX):
        off = k * INVEST_SIZE
        if struct.unpack_from("<Q", raw, off)[0] != mark:
            break
        tries = struct.unpack_from("<i", raw, off + 0x10)[0]
        ident = raw[off + 0x28:off + 0x48]          # mapa, rank, monstros, modificadores
        if not 0 <= tries <= 99:
            continue
        known = state.get(k)
        if known and known[0] == ident and tries < known[1]:
            wr(g, header + INVEST + off + 0x10, "int32", known[1])
            tries = known[1]
        seen[k] = (ident, tries)
    state.clear()
    state.update(seen)


# ------------------------------------------------- armas (HunterPie legado: Player.cs)
# A "mecanica" e [EQ,0x50,0x76B0,0]; o HunterPie conta a partir de +0x236C.
HAMMER, GUNLANCE, BOW, HEAVY_BOWGUN, LIGHT_BOWGUN = 4, 7, 11, 12, 13


def hammer(g, state):
    """Carga: nivel em +0x235C (1 a 3). Quando a carga comeca, pula para 3."""
    m = mechanics(g, HAMMER)
    level = rd(g, m + 0x235C, "int32") if m else None
    if level in (1, 2):
        wr(g, m + 0x235C, "int32", 3)


def gunlance_ammo(g, state):
    """Cartuchos: atual +0x236C, total +0x2368. Estaca: atual +0x2378, total +0x237C."""
    m = mechanics(g, GUNLANCE)
    if not m:
        return
    for now_off, top_off in ((0x236C, 0x2368), (0x2378, 0x237C)):
        now, top = rd(g, m + now_off, "int32"), rd(g, m + top_off, "int32")
        if now is not None and top and 1 <= top <= 10 and 0 <= now < top:
            wr(g, m + now_off, "int32", top)


def gunlance_heat(g, state):
    """Espera do Fogo de Wyvern (buffs +0xC20): zera quando esta contando."""
    if weapon(g)[1] != GUNLANCE:
        return
    base = chain(g, EQ, 0x50, 0x7D20, 0x0)
    value = rd(g, base + 0xC20, "float") if base else None
    if value and 0 < value <= 1000:
        wr(g, base + 0xC20, "float", 0.0)


def bow(g, state):
    """Nivel de carga +0x23B4 e maximo +0x23B8: deixa sempre no maximo."""
    m = mechanics(g, BOW)
    level = rd(g, m + 0x23B4, "int32") if m else None
    top = rd(g, m + 0x23B8, "int32") if m else None
    if level is not None and top and 1 <= top <= 5 and 0 <= level < top:
        wr(g, m + 0x23B4, "int32", top)


def bowgun_ammo(g, state):
    """40 tipos de municao a partir de +0x23A0, 0x18 bytes cada:
    [? 8][no pente 4][total 4][tamanho do pente 4][? 4]. Mantem o pente cheio."""
    kind = weapon(g)[1]
    if kind not in (HEAVY_BOWGUN, LIGHT_BOWGUN):
        return
    m = chain(g, EQ, 0x50, 0x76B0, 0x0)
    raw = g.read(m + 0x23A0, 40 * 0x18) if m else None
    if not raw:
        return
    for k in range(40):
        loaded, total, clip = struct.unpack_from("<iii", raw, k * 0x18 + 8)
        if not (0 <= loaded <= 99 and 0 <= total <= 999 and 0 <= clip <= 20):
            return      # formato estranho: nada e escrito
    for k in range(40):
        loaded, total, clip = struct.unpack_from("<iii", raw, k * 0x18 + 8)
        target = min(clip, total) if total else 0
        if clip and loaded < target:
            wr(g, m + 0x23A0 + k * 0x18 + 8, "int32", target)


# Status da arma equipada, na mecanica (da .CT: player_data 1D14,76B0,80 ...):
# ataque +0x1D14, afinidade +0x1D1C, elemento +0x1D20, ataque elemental +0x1D24,
# desvio (bowguns) +0x1D40. O jogo grava de novo quando a arma muda.
AFFINITY, ELEMENT_TYPE, ELEMENT, DEVIATION = 0x1D1C, 0x1D20, 0x1D24, 0x1D40


def _override(g, state, off, make, kinds=None):
    """Troca um status da arma por make(original) e lembra o original para desfazer."""
    addr, kind = weapon(g)
    m = chain(g, EQ, 0x50, 0x76B0, 0x0)
    if kind is None or not m or (kinds and kind not in kinds):
        return
    cur = rd(g, m + off, "int32")
    if cur is None or not -100 <= cur <= 5000:
        return
    key = (m, kind)
    if state.get("key") != key or cur != state.get("set"):
        state["key"], state["orig"], state["addr"] = key, cur, m + off   # arma nova ou jogo regravou
    new = make(state["orig"])
    if new is None:
        return
    if new != cur:
        wr(g, m + off, "int32", new)
    state["set"] = new


def _restore(g, state):
    addr = state.get("addr")
    if addr and rd(g, addr, "int32") == state.get("set"):
        wr(g, addr, "int32", state["orig"])


def full_critical(g, state):
    _override(g, state, AFFINITY, lambda orig: 100)


def super_element(g, state):
    factor = state.pop("value", None) or state.get("_factor", 5.0)
    state["_factor"] = factor
    m = chain(g, EQ, 0x50, 0x76B0, 0x0)
    if not m or not rd(g, m + ELEMENT_TYPE, "int32"):
        return      # arma sem elemento
    _override(g, state, ELEMENT, lambda orig: min(int(orig * factor), 2000) if orig > 0 else None)


def no_deviation(g, state):
    _override(g, state, DEVIATION, lambda orig: 0, kinds=(12, 13))


# Uniao do Amigato com as tribos (tela Palico Unity): XP em 7 int32 depois das engenhocas.
# Na ordem: Bugtrappers, Protectors, Troupers, Plunderers, Gajalaka, ? (0 no save do
# usuario) e Tailraider Monsters. Nivel 10 = 2100 (conferido na tela em 2026-12-19).
UNITY, UNITY_COUNT, UNITY_MAX_XP = 0x1026A0, 7, 2100


def palico_unity(g, state):
    """Uniao no maximo, so para as tribos que o Amigato ja conhece (XP maior que 0)."""
    if not palico_found(g):
        return
    base = save_header(g) + UNITY
    raw = g.read(base, 4 * UNITY_COUNT)
    if not raw:
        return
    values = struct.unpack("<%di" % UNITY_COUNT, raw)
    if any(not 0 <= v <= UNITY_MAX_XP for v in values):
        return      # formato diferente do esperado: nada e escrito
    for k, value in enumerate(values):
        if 0 < value < UNITY_MAX_XP:
            wr(g, base + 4 * k, "int32", UNITY_MAX_XP)


# Dicas de tesouro (Pawswap): um registro por regiao, a cada 0x40 bytes, na mesma ordem da
# uniao com as tribos. +8 dica nova, +C dica aberta (indice do tesouro, -1 = nenhuma),
# +10 etapa da dica e +14 tesouros achados (um bit cada; aqui nunca escrevemos, porque
# ha conquistas da Steam por achar tesouros). Testado no jogo em 2026-12-19: com a dica
# aberta assim, o tesouro 4 da Ancient Forest foi desenterrado e contado.
TIPS, TIP_SIZE, TIP_REGIONS, TREASURES = 0x269860, 0x40, 6, 10
TIP_WAIT = 3.0                  # segundos parado antes de abrir a proxima


def _next_tip(new, active, stage, found):
    """Indice do proximo tesouro a abrir, ou None se nao ha o que fazer."""
    if not (-1 <= new < TREASURES and -1 <= active < TREASURES and -1 <= stage < TREASURES
            and 0 <= found < 1 << TREASURES):
        return None             # formato diferente do esperado
    if new != -1 or (active != -1 and not found >> active & 1):
        return None             # ja ha uma dica esperando
    return next((k for k in range(TREASURES) if not found >> k & 1), None)


def treasure_tips(g, state):
    """Abre a dica do proximo tesouro nas regioes sem dica aberta, so das tribos conhecidas."""
    header = save_header(g)
    raw = g.read(header + TIPS, TIP_SIZE * TIP_REGIONS) if header else None
    unity = g.read(header + UNITY, 4 * TIP_REGIONS) if header else None
    if not raw or not unity:
        state.clear()
        return
    unity = struct.unpack("<%di" % TIP_REGIONS, unity)
    if len({raw[TIP_SIZE * r:TIP_SIZE * r + 8] for r in range(TIP_REGIONS)}) != 1 or \
            any(not 0 <= xp <= UNITY_MAX_XP for xp in unity):
        return                  # formato diferente do esperado: nada e escrito
    # o jogo fecha a dica e conta o tesouro em passos: so agir com tudo parado
    now = time.time()
    if state.get("raw") != raw or state.get("header") != header:
        state.update(raw=raw, header=header, since=now)
        return
    if now - state["since"] < TIP_WAIT:
        return
    for r in range(TIP_REGIONS):
        tip = _next_tip(*struct.unpack_from("<4i", raw, TIP_SIZE * r + 8))
        if tip is not None and unity[r] > 0:
            base = header + TIPS + TIP_SIZE * r
            wr(g, base + 0x10, "int32", 0)
            wr(g, base + 0xC, "int32", tip)


# opcoes que gravam coisas que ficam no save: a janela faz copia do save antes de ligar
SAVE_TOGGLES = {"CTRL+NUM3", "CTRL+NUM8", "CTRL+NUM9", "CTRL+F6", "ALT+F5",
                "ALT+INSERT", "ALT+DELETE", "CTRL+F1", "CTRL+F2", "CTRL+F10", "ALT+F9", "CTRL+NUM0", "ALT+F10", "CTRL+NUM5", "CTRL+F5", "CTRL+F4",
                "ALT+F11"}


# ------------------------------------------------------------------ lista
def show_monsters(g, state):
    pass  # so leitura: a janela mostra a lista


# (tecla mostrada, tecla interna, ingles, portugues, funcao ou None, tipo)
# funcao None = ainda nao disponivel.
NUM = [
    ("Num 1", "NUM1", "Infinite Health", "Vida infinita", health, "toggle"),
    ("Num -", "NUMMINUS", "God Mode (No Damage)", "Modo deus (sem dano)", god_mode, "toggle"),
    ("Num 2", "NUM2", "Infinite Stamina", "Stamina infinita", stamina, "toggle"),
    ("Num 3", "NUM3", "Max Sharpness", "Nitidez no máximo", sharpness, "toggle"),
    ("Num 4", "NUM4", "Infinite Item Pouch Items", "Itens da bolsa infinitos", infinite_pouch, "toggle"),
    ("Num 5", "NUM5", "Infinite Slinger Ammo", "Munição do estilingue infinita", infinite_slinger, "toggle"),
    ("Num 6", "NUM6", "Mantles No Cooldown", "Mantos sem recarga", mantle_no_cooldown, "toggle"),
    ("Num 7", "NUM7", "Set Game Speed", "Velocidade do jogo", game_speed, "toggle"),
    ("Num 8", "NUM8", "One Hit Destroy Body Parts", "Quebrar partes em um golpe", break_parts, "toggle"),
    ("Num 9", "NUM9", "One Hit Wound (Easy Capture)", "Ferir em um golpe (captura fácil)", easy_capture, "toggle"),
    ("Num 0", "NUM0", "One Hit Kill", "Abate em um golpe", one_hit_kill, "toggle"),
    ("Num .", "NUMDOT", "100% Critical Hit", "100% de acerto crítico", full_critical, "toggle"),
    ("Num +", "NUMPLUS", "Super Weapon Elemental Effects", "Super efeitos elementais", super_element, "toggle"),
    ("Ctrl+Num 1", "CTRL+NUM1", "Edit Zenny", "Editar zeni", None, "zenny"),
    ("Ctrl+Num 2", "CTRL+NUM2", "Edit Research Points", "Editar pontos de pesquisa", None, "points"),
    ("Ctrl+Num 3", "CTRL+NUM3", "Infinite Lucky Vouchers", "Vales da sorte infinitos", lucky_vouchers, "toggle"),
    ("Ctrl+Num 4", "CTRL+NUM4", "Edit Item Quantity (Item Box)", "Editar quantidade de itens (baú)", None, "items"),
    ("Ctrl+Num 5", "CTRL+NUM5", "Forge/Upgrade/Augment Without Requirements", "Forjar, melhorar e aumentar sem requisitos", crafting, "toggle"),
    ("Ctrl+Num 8", "CTRL+NUM8", "Max Palico Level", "Nível máximo do Amigato", max_palico_level, "toggle"),
    ("Ctrl+Num 9", "CTRL+NUM9", "Max Palico Gadget Proficiency", "Proficiência máxima das engenhocas", palico_gadgets, "toggle"),
    ("Ctrl+Num 0", "CTRL+NUM0", "Max Tailraiders Level", "Nível máximo dos Tailraiders", palico_unity, "toggle"),
    ("Ctrl+Num .", "CTRL+NUMDOT", "Palico Gadgets No Cooldown", "Engenhocas do Amigato sem recarga", palico_gadget_cooldown, "toggle"),
    ("Ctrl+Num +", "CTRL+NUMPLUS", "Discover All Monsters On Map", "Revelar monstros no mapa", scoutfly_power_up, "toggle"),
]

EXTRA = [
    ("Ctrl+Home", "CTRL+HOME", "Infinite Buff Duration", "Buffs sem expirar", buffs, "toggle"),
    ("Ctrl+PageUp", "CTRL+PAGEUP", "Show Monster Health", "Mostrar vida do monstro", show_monsters, "toggle"),
    ("Ctrl+Insert", "CTRL+INSERT", "Edit Player's Name", "Editar nome do caçador", None, "name"),
    ("Ctrl+Delete", "CTRL+DELETE", "Edit Palico's Name", "Editar nome do Amigato", None, "palico"),
    ("Alt+Insert", "ALT+INSERT", "Infinite Character Edit Vouchers", "Vales de edição do caçador infinitos", hunter_edit_vouchers, "toggle"),
    ("Alt+Delete", "ALT+DELETE", "Infinite Palico Edit Vouchers", "Vales de edição do Amigato infinitos", palico_edit_vouchers, "toggle"),
    ("Ctrl+F1", "CTRL+F1", "Research Point Multiplier", "Multiplicador de pontos de pesquisa", research_multiplier, "toggle"),
    ("Ctrl+F2", "CTRL+F2", "Hunter Exp Multiplier", "Multiplicador de XP de caçador", hunter_xp_multiplier, "toggle"),
    ("Ctrl+F3", "CTRL+F3", "Damage Multiplier", "Multiplicador de dano", damage_multiplier, "toggle"),
    ("Ctrl+F4", "CTRL+F4", "Get All Rewards (Normal+Rare)", "Todas as recompensas", all_rewards, "toggle"),
    ("Ctrl+F5", "CTRL+F5", "10x Bonus/Expedition Rewards", "Recompensas bônus 10x", reward_bonus, "toggle"),
    ("Ctrl+F6", "CTRL+F6", "Max Monster Research Level", "Pesquisa de monstros no máximo", monster_research, "toggle"),
    ("Ctrl+F7", "CTRL+F7", "Infinite Mantles Duration", "Mantos com duração infinita", mantle_duration, "toggle"),
    ("Ctrl+F8", "CTRL+F8", "Infinite Resource Gathering", "Coleta infinita", gathering, "toggle"),
    ("Ctrl+F10", "CTRL+F10", "Master Exp Multiplier", "Multiplicador de XP de mestre", master_xp_multiplier, "toggle"),
    ("Ctrl+F11", "CTRL+F11", "Defense Multiplier", "Multiplicador de defesa", defense_multiplier, "toggle"),
    ("Alt+F5", "ALT+F5", "Max Guiding Lands Region Level", "Terras Guia no nível máximo", guiding_lands, "toggle"),
    ("Alt+F7", "ALT+F7", "Change Hunter Rank", "Mudar Rank de Caçador", None, "hr"),
    ("Alt+F8", "ALT+F8", "Change Master Rank", "Mudar Rank de Mestre", None, "mr"),
    ("Alt+F9", "ALT+F9", "Infinite Investigations", "Investigações infinitas", infinite_investigations, "toggle"),
    ("Alt+F10", "ALT+F10", "Guiding Lands Lures Level 7", "Iscas das Terras Guia no nível 7", guiding_lands_lures, "toggle"),
    ("Alt+F11", "ALT+F11", "Open Treasure Tips (Pawswap)", "Abrir dicas de tesouro (Pawswap)", treasure_tips, "toggle"),
]

WEAPONS = [
    ("Alt+Num 1", "ALT+NUM1", "Long Sword: Max Spirit Gauge", "Long Sword: barra de espírito cheia", long_sword, "toggle"),
    ("Alt+Num 2", "ALT+NUM2", "Great Sword: Instant Charge", "Great Sword: carga instantânea", great_sword, "toggle"),
    ("Alt+Num 3", "ALT+NUM3", "Hammer: Quick Charge", "Martelo: carga rápida", hammer, "toggle"),
    ("Alt+Num 4", "ALT+NUM4", "Charge Blade: Max Charge", "Charge Blade: frascos cheios", charge_blade, "toggle"),
    ("Alt+Num 5", "ALT+NUM5", "Switch Axe: Amped State", "Switch Axe: estado energizado", switch_axe_amped, "toggle"),
    ("Alt+Home", "ALT+HOME", "Switch Axe: Max Charge", "Switch Axe: energia cheia", switch_axe_charge, "toggle"),
    ("Alt+Num 6", "ALT+NUM6", "Gunlance: No Reload", "Gunlance: sem recarregar", gunlance_ammo, "toggle"),
    ("Alt+Num 7", "ALT+NUM7", "Gunlance: No Overheat", "Gunlance: sem superaquecer", gunlance_heat, "toggle"),
    ("Alt+Num 8", "ALT+NUM8", "Bow: Instant Charge", "Arco: carga instantânea", bow, "toggle"),
    ("Alt+Num 9", "ALT+NUM9", "Dual Blades: Max Demon Gauge", "Dual Blades: barra demônio cheia", dual_blades, "toggle"),
    ("Alt+Num 0", "ALT+NUM0", "Insect Glaive: Infinite Extract Duration", "Insect Glaive: extratos sem expirar", insect_glaive, "toggle"),
    ("Alt+Num .", "ALT+NUMDOT", "All Bowguns: No Reload", "Bowguns: sem recarregar", bowgun_ammo, "toggle"),
    ("Alt+Num +", "ALT+NUMPLUS", "All Bowguns: No Deviation", "Bowguns: sem desvio", no_deviation, "toggle"),
    ("Alt+Num -", "ALT+NUMMINUS", "Heavy Bowgun: Rapid Fire", "Heavy Bowgun: tiro rápido", None, None),  # script da .CT desatualizado: 2 candidatos em +9C4, testar no jogo
    ("Alt+PageUp", "ALT+PAGEUP", "All Bowguns: Ignore Range (Best Damage)", "Bowguns: ignorar distância", None, None),
    ("Alt+End", "ALT+END", "All Weapons: Max Frostcraft", "Todas: Frostcraft no máximo", frostcraft, "toggle"),
]

COLUMNS = [NUM, EXTRA, WEAPONS]

# opcoes com um numero escolhido na janela: tecla -> (padrao, minimo, maximo)
VALUES = {"CTRL+F1": (2.0, 1.0, 100.0), "CTRL+F3": (2.0, 1.0, 100.0),
          "CTRL+F11": (2.0, 1.0, 100.0), "CTRL+F2": (2.0, 1.0, 100.0),
          "CTRL+F10": (2.0, 1.0, 100.0), "NUMPLUS": (5.0, 1.0, 20.0),
          "NUM7": (2.0, 0.1, 10.0)}

# chamadas ao desligar a opcao (desfazem o que ela mudou)
UNDO = {"NUM0": one_hit_kill_off, "NUM7": game_speed_off, "NUMMINUS": god_mode_off, "CTRL+F8": gathering_off, "CTRL+NUMPLUS": scoutfly_power_up_off, "CTRL+NUM5": crafting_off, "ALT+NUMMINUS": hbg_rapid_fire_off, "NUMDOT": _restore, "NUMPLUS": _restore, "ALT+NUMPLUS": _restore}
