"""
Funcoes do trainer do Monster Hunter: World (versao 421810). Use SOMENTE OFFLINE.
So le e escreve dados na memoria do jogo; nao altera codigo e nao usa rede.

Enderecos e estruturas: HunterPie (github.com/HunterPie/HunterPie, Apache-2.0).
"""
import json
import os
import struct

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

HERE = os.path.dirname(os.path.abspath(__file__))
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
def monsters(g):
    """Lista (codigo, vida atual, vida maxima, endereco da vida atual)."""
    base = chain(g, 0x0500CF40, 0x38)
    raw = g.read(base, 128 * 8) if base else None
    found = []
    for component in struct.unpack("<128Q", raw) if raw else ():
        monster = rd_ptr(g, component + 0x138) if component else 0
        name = g.read(monster + 0x2A0, 32) if monster else None
        if not name or not name.startswith(b"em\\em") or name.startswith(b"em\\ems"):
            continue
        hp = rd_ptr(g, monster + 0x7670)
        top = rd(g, hp + 0x60, "float") if hp else None
        current = rd(g, hp + 0x64, "float") if hp else None
        if top and current is not None and 1 < top < 1e7:
            code = name.split(b"\0")[0].decode("ascii", "replace").split("\\")[1]
            found.append((code, current, top, hp + 0x64))
    return found


def one_hit_kill(g, state):
    for _, current, _, addr in monsters(g):
        if current > 1:
            wr(g, addr, "float", 1.0)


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
    base = chain(g, 0x0500CF40, 0x38)
    raw = g.read(base, 128 * 8) if base else None
    for component in struct.unpack("<128Q", raw) if raw else ():
        monster = rd_ptr(g, component + 0x138) if component else 0
        name = g.read(monster + 0x2A0, 8) if monster else None
        if not name or not name.startswith(b"em\\em") or name.startswith(b"em\\ems"):
            continue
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


def research_multiplier(g, state):
    factor = state.pop("value", None) or state.get("_factor", 2.0)
    state["_factor"] = factor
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
                 19: 4, 20: 4, 25: 4,   # Lavasioth, Deviljho, Nergigante
                 22: 7, 37: 7, 39: 4}   # Uragaan, Dodogama, Bazelgeuse


def research_cap(index):
    return 4 if index >= ICEBORNE_FIRST else RESEARCH_CAPS.get(index)


def monster_research(g, state):
    header = save_header(g)
    if header is None:
        return
    base = header + RESEARCH
    levels = g.read(base + RESEARCH_LEVEL, 128 * 4)
    xps = g.read(base + RESEARCH_XP, 128 * 4)
    if not levels or not xps:
        return
    levels = struct.unpack("<128i", levels)
    xps = struct.unpack("<128f", xps)
    if any(not 0 <= lv <= 9 for lv in levels) or any(not 0 <= xp < 1e7 for xp in xps):
        return      # formato diferente do esperado: nada e escrito
    for k, (lv, xp) in enumerate(zip(levels, xps)):
        # so monstros que ja tem pesquisa (os pequenos ficam com 0)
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


# Tailraiders (Safari): membros das equipes no save. Antes do nome (32 bytes) ficam
# 3 int32: caca, coleta, pesquisa; em nome+0x80 fica o papel (1 e 3 = membros
# principais, 4 = acompanhante de tribo). O Dante do usuario tem 10 = valor aceito.
# 4 blocos de 0x540 bytes: 3 equipes salvas (mostradas na tela) + a equipe em Safari;
# 3 membros por bloco, a cada 0x1B0 bytes.
TAILRAIDERS = tuple(0x1035B4 + 0x540 * b + 0x1B0 * m for b in range(4) for m in range(3))
TAILRAIDER_MAX = 10


def tailraiders(g, state):
    header = save_header(g)
    if header is None:
        return
    for name_off in TAILRAIDERS:
        raw = g.read(header + name_off - 0xC, 0xC + 0x84)
        if not raw:
            continue
        stats = struct.unpack_from("<3i", raw, 0)
        name = raw[0xC:0xC + 32].split(b"\0")[0]
        role = struct.unpack_from("<i", raw, 0xC + 0x80)[0]
        if not name or not name.isascii() or not name.decode().isprintable():
            continue
        if role not in (1, 3) or any(not 0 <= s <= TAILRAIDER_MAX for s in stats):
            continue
        for k, s in enumerate(stats):
            if s < TAILRAIDER_MAX:
                wr(g, header + name_off - 0xC + 4 * k, "int32", TAILRAIDER_MAX)


# opcoes que gravam coisas que ficam no save: a janela faz copia do save antes de ligar
SAVE_TOGGLES = {"CTRL+NUM3", "CTRL+NUM8", "CTRL+NUM9", "CTRL+F6", "ALT+F5",
                "ALT+INSERT", "ALT+DELETE", "CTRL+F1", "CTRL+F2", "CTRL+F10", "ALT+F9", "CTRL+NUM0", "ALT+F10", "CTRL+NUM5"}


# ------------------------------------------------------------------ lista
def show_monsters(g, state):
    pass  # so leitura: a janela mostra a lista


# (tecla mostrada, tecla interna, ingles, portugues, funcao ou None, tipo)
# funcao None = ainda nao disponivel.
NUM = [
    ("Num 1", "NUM1", "Infinite Health", "Vida infinita", health, "toggle"),
    ("Num -", "NUMMINUS", "God Mode/Ignore Hits", "Modo deus/Ignorar golpes", None, None),
    ("Num 2", "NUM2", "Infinite Stamina", "Stamina infinita", stamina, "toggle"),
    ("Num 3", "NUM3", "Max Sharpness", "Nitidez no máximo", sharpness, "toggle"),
    ("Num 4", "NUM4", "Infinite Item Pouch Items", "Itens da bolsa infinitos", infinite_pouch, "toggle"),
    ("Num 5", "NUM5", "Infinite Slinger Ammo", "Munição do estilingue infinita", infinite_slinger, "toggle"),
    ("Num 6", "NUM6", "Mantles No Cooldown", "Mantos sem recarga", mantle_no_cooldown, "toggle"),
    ("Num 7", "NUM7", "Set Game Speed", "Velocidade do jogo", None, None),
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
    ("Ctrl+Num 0", "CTRL+NUM0", "Max Tailraiders Level", "Nível máximo dos Tailraiders", None, None),  # desligada a pedido: so vale no proximo Safari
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
    ("Ctrl+F4", "CTRL+F4", "Get All Rewards (Normal+Rare)", "Todas as recompensas", None, None),
    ("Ctrl+F5", "CTRL+F5", "10x Bonus/Expedition Rewards", "Recompensas bônus 10x", None, None),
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
          "CTRL+F10": (2.0, 1.0, 100.0), "NUMPLUS": (5.0, 1.0, 20.0)}

# chamadas ao desligar a opcao (desfazem o que ela mudou)
UNDO = {"CTRL+F8": gathering_off, "CTRL+NUMPLUS": scoutfly_power_up_off, "CTRL+NUM5": crafting_off, "ALT+NUMMINUS": hbg_rapid_fire_off, "NUMDOT": _restore, "NUMPLUS": _restore, "ALT+NUMPLUS": _restore}
