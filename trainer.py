#!/usr/bin/env python3
"""
Mini trainer para Monster Hunter: World. Use SOMENTE OFFLINE.

    python trainer.py         roda o trainer (le features.json)
    python trainer.py scan    scanner de memoria para achar enderecos

Windows 64-bit. Abra o jogo antes. Se der "acesso negado", use um terminal
como Administrador.

So le e escreve valores na memoria do processo do jogo: sem injecao de codigo
e sem rede.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import struct
import sys
import time

PROCESS_NAME = "MonsterHunterWorld.exe"


def app_dir():
    """Pasta onde o trainer guarda as coisas dele: ao lado do .exe quando compilado,
    senao a pasta do codigo."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def resource_dir():
    """Arquivos que vao dentro do .exe (o PyInstaller os descompacta em _MEIPASS)."""
    return getattr(sys, "_MEIPASS", app_dir())


def steam_dir():
    """Pasta da Steam pelo registro do Windows (cada um instala num lugar)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            path = os.path.normpath(winreg.QueryValueEx(key, "SteamPath")[0])
        if os.path.isdir(path):
            return path
    except (OSError, ImportError):
        pass
    return os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Steam")


CONFIG = os.path.join(app_dir(), "features.json")
TYPES = {"int8": "b", "uint8": "B", "int16": "h", "int32": "i", "int64": "q",
         "float": "f", "double": "d"}

# ------------------------------------------------------------------ teclas
VK = {"F%d" % i: 0x6F + i for i in range(1, 13)}
VK.update({"NUM%d" % i: 0x60 + i for i in range(10)})
VK.update({"NUMMUL": 0x6A, "NUMPLUS": 0x6B, "NUMMINUS": 0x6D, "NUMDOT": 0x6E,
           "NUMDIV": 0x6F, "HOME": 0x24, "END": 0x23, "INSERT": 0x2D, "DELETE": 0x2E})
MODS = {"CTRL": 0x11, "ALT": 0x12, "SHIFT": 0x10}


def parse_hotkey(text):
    parts = [p.strip().upper() for p in text.split("+")]
    key = parts[-1]
    if key not in VK or any(p not in MODS for p in parts[:-1]):
        raise ValueError("tecla desconhecida: " + text)
    return {MODS[p] for p in parts[:-1]}, VK[key]


def parse_value(typ, text):
    return float(text) if TYPES[typ] in "fd" else int(text)


# ------------------------------------------------------------------ Windows
class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD),
                ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", wt.LONG), ("dwFlags", wt.DWORD),
                ("szExeFile", wt.WCHAR * 260)]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("th32ModuleID", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("GlblcntUsage", wt.DWORD), ("ProccntUsage", wt.DWORD),
                ("modBaseAddr", ctypes.c_void_p), ("modBaseSize", wt.DWORD),
                ("hModule", ctypes.c_void_p), ("szModule", wt.WCHAR * 256),
                ("szExePath", wt.WCHAR * 260)]


class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                ("AllocationProtect", wt.DWORD), ("PartitionId", wt.WORD),
                ("RegionSize", ctypes.c_size_t), ("State", wt.DWORD),
                ("Protect", wt.DWORD), ("Type", wt.DWORD)]


k32 = u32 = None


def load_windows():
    global k32, u32
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    u32 = ctypes.WinDLL("user32", use_last_error=True)

    def sig(fn, res, *args):
        fn.restype, fn.argtypes = res, list(args)

    ptr, size = ctypes.c_void_p, ctypes.c_size_t
    psize = ctypes.POINTER(size)
    sig(k32.OpenProcess, wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
    sig(k32.CloseHandle, wt.BOOL, wt.HANDLE)
    sig(k32.ReadProcessMemory, wt.BOOL, wt.HANDLE, ptr, ptr, size, psize)
    sig(k32.WriteProcessMemory, wt.BOOL, wt.HANDLE, ptr, ptr, size, psize)
    sig(k32.VirtualQueryEx, size, wt.HANDLE, ptr, ptr, size)
    sig(k32.VirtualAllocEx, ptr, wt.HANDLE, ptr, size, wt.DWORD, wt.DWORD)
    sig(k32.VirtualProtectEx, wt.BOOL, wt.HANDLE, ptr, size, wt.DWORD, ctypes.POINTER(wt.DWORD))
    sig(k32.FlushInstructionCache, wt.BOOL, wt.HANDLE, ptr, size)
    sig(k32.CreateToolhelp32Snapshot, wt.HANDLE, wt.DWORD, wt.DWORD)
    for name in ("Process32FirstW", "Process32NextW", "Module32FirstW", "Module32NextW"):
        sig(getattr(k32, name), wt.BOOL, wt.HANDLE, ptr)
    sig(u32.GetAsyncKeyState, ctypes.c_short, ctypes.c_int)


def is_down(vk):
    return bool(u32.GetAsyncKeyState(vk) & 0x8000)


def snapshot_entries(flags, pid, entry_type, first, nxt):
    snap = k32.CreateToolhelp32Snapshot(flags, pid)
    if snap in (None, ctypes.c_void_p(-1).value):
        return
    try:
        entry = entry_type()
        entry.dwSize = ctypes.sizeof(entry)
        ok = first(snap, ctypes.byref(entry))
        while ok:
            yield entry
            ok = nxt(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)


# ------------------------------------------------------------------ jogo
class Game:
    def __init__(self, name=PROCESS_NAME):
        self.name = name.lower()
        self.pid = self.h = None
        self.base = self.size = 0

    def attach(self):
        pid = None
        for e in snapshot_entries(0x2, 0, PROCESSENTRY32W,
                                  k32.Process32FirstW, k32.Process32NextW):
            if e.szExeFile.lower() == self.name:
                pid = e.th32ProcessID
                break
        if pid is None:
            return False
        # QUERY_INFORMATION | VM_OPERATION | VM_READ | VM_WRITE
        h = k32.OpenProcess(0x0400 | 0x0008 | 0x0010 | 0x0020, False, pid)
        if not h:
            sys.exit("Nao consegui abrir o processo (erro %d). Use um terminal como "
                     "Administrador." % ctypes.get_last_error())
        base = size = 0
        for m in snapshot_entries(0x8 | 0x10, pid, MODULEENTRY32W,
                                  k32.Module32FirstW, k32.Module32NextW):
            if m.szModule.lower() == self.name:
                base, size = m.modBaseAddr, m.modBaseSize
                break
        if not base:
            k32.CloseHandle(h)
            return False
        self.pid, self.h, self.base, self.size = pid, h, base, size
        return True

    def read(self, addr, n):
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t(0)
        ok = k32.ReadProcessMemory(self.h, addr, buf, n, ctypes.byref(got))
        return buf.raw if ok and got.value == n else None

    def alive(self):
        return self.read(self.base, 1) is not None

    def read_val(self, addr, typ):
        raw = self.read(addr, struct.calcsize(TYPES[typ]))
        return struct.unpack("<" + TYPES[typ], raw)[0] if raw else None

    def write_val(self, addr, typ, value):
        return self.write(addr, struct.pack("<" + TYPES[typ], value))

    def write(self, addr, data):
        got = ctypes.c_size_t(0)
        return bool(k32.WriteProcessMemory(self.h, addr, data, len(data), ctypes.byref(got)))

    # ---- patches de codigo (so para as opcoes que pedem isso) ----
    def write_code(self, addr, data):
        """Grava em codigo do jogo: libera a pagina, grava, devolve a protecao."""
        old = wt.DWORD()
        if not k32.VirtualProtectEx(self.h, addr, len(data), 0x40, ctypes.byref(old)):
            return False
        ok = self.write(addr, data)
        k32.VirtualProtectEx(self.h, addr, len(data), old.value, ctypes.byref(wt.DWORD()))
        k32.FlushInstructionCache(self.h, addr, len(data))
        return ok

    def alloc_near(self, size=0x1000):
        """Memoria executavel a menos de 2 GB do exe (para jmp de 5 bytes)."""
        step = 0x10000
        start = (self.base - 0x10000000) & ~(step - 1)
        for k in range(0x800):                  # ate ~128 MB para cada lado
            for hint in (start - k * step, ((self.base + self.size) & ~(step - 1)) + (k + 16) * step):
                if not 0x10000 < hint < 0x7FFFFFFF0000:
                    continue
                addr = k32.VirtualAllocEx(self.h, hint, size, 0x3000, 0x40)
                if addr:
                    return addr
        return 0

    def find_cave(self, size):
        """Sobra zerada no fim de uma secao de codigo do exe (nunca executada).
        Usada quando nao ha memoria livre perto do jogo para alocar."""
        mbi = MBI()
        addr, need = self.base, size + 64
        while addr < self.base + self.size:
            if not k32.VirtualQueryEx(self.h, addr, ctypes.byref(mbi), ctypes.sizeof(mbi)):
                break
            base, length = mbi.BaseAddress or 0, mbi.RegionSize
            if mbi.Protect in (0x10, 0x20, 0x40, 0x80):
                tail = self.read(base + length - 0x1000, 0x1000)
                if tail and tail.endswith(b"\x00" * need):
                    run = len(tail) - len(tail.rstrip(b"\x00"))
                    start = base + length - run + 32
                    return (start + 15) & ~15
            addr = base + length
        return 0

    def find_code(self, pattern):
        """Primeiro endereco do exe com a sequencia (como o aobscanmodule do Cheat Engine)."""
        needle = bytes.fromhex(pattern.replace(" ", ""))
        chunk = 0x100000
        for off in range(0, self.size, chunk):
            raw = self.read(self.base + off, min(chunk + len(needle), self.size - off))
            if raw:
                i = raw.find(needle)
                if 0 <= i < chunk:
                    return self.base + off + i
        return 0

    def resolve(self, spec):
        """Cadeia de ponteiros no estilo Cheat Engine.
        {"offsets": ["0x1234", "0x10", "0x8"]}: o primeiro e somado a base do jogo,
        depois a cada passo le o ponteiro e soma o proximo."""
        offs = [int(str(o), 0) for o in spec["offsets"]]
        cur = self.base + offs[0]
        for off in offs[1:]:
            raw = self.read(cur, 8)
            if not raw:
                return None
            pointer = struct.unpack("<Q", raw)[0]
            if not pointer:
                return None
            cur = pointer + off
        return cur

    def writable_regions(self):
        mbi = MBI()
        addr = 0
        while addr < 0x7FFFFFFEFFFF:
            if not k32.VirtualQueryEx(self.h, addr, ctypes.byref(mbi), ctypes.sizeof(mbi)):
                break
            base, size = mbi.BaseAddress or 0, mbi.RegionSize
            # commitado, gravavel, sem PAGE_GUARD nem NOACCESS
            if mbi.State == 0x1000 and mbi.Protect & 0xCC and not mbi.Protect & 0x101:
                yield base, size
            addr = base + size


# ------------------------------------------------------------------ trainer
def load_features(path=CONFIG):
    with open(path, "r", encoding="utf-8") as f:
        feats = json.load(f)["features"]
    for item in feats:
        item["_mods"], item["_vk"] = parse_hotkey(item["hotkey"])
        item["_on"] = item["_prev"] = False
        if item.get("type", "int32") not in TYPES:
            raise ValueError("tipo desconhecido em " + item["name"])
    return feats


def read_spec(game, spec, typ):
    addr = game.resolve(spec)
    return game.read_val(addr, spec.get("type", typ)) if addr else None


def apply_feature(game, feat):
    """Escreve o valor da funcao. Nao escreve nada se algo parecer errado
    (tela de carregamento, arma sem nitidez etc.)."""
    typ = feat.get("type", "int32")
    rule = feat.get("check")
    if rule:
        seen = read_spec(game, rule, typ)
        if seen is None or not rule["min"] <= seen <= rule["max"]:
            return
    addr = game.resolve(feat["address"])
    if not addr:
        return
    if "value_from" in feat:            # copia outro campo (ex.: vida maxima)
        value = read_spec(game, feat["value_from"], typ)
    elif feat.get("value") == "lock":   # congela o valor de quando foi ligado
        if feat.get("_locked") is None:
            current = game.read_val(addr, typ)
            if current and 0 < current <= feat.get("limit", float("inf")):
                feat["_locked"] = current
        value = feat.get("_locked")
    else:
        value = feat.get("value")
    if value is None or not 0 < value <= feat.get("limit", float("inf")):
        return
    game.write_val(addr, typ, value)


def wait_for_game():
    game = Game()
    print("Procurando %s ..." % PROCESS_NAME)
    while not game.attach():
        time.sleep(1.0)
    print("Anexado (pid %d)." % game.pid)
    return game


def run_trainer():
    feats = load_features()
    game = wait_for_game()
    print("\n%-28s %s" % ("Funcao", "Tecla"))
    for f in feats:
        note = "" if f.get("address") else "   [sem endereco]"
        print("%-28s %s%s" % (f["name"], f["hotkey"], note))
    print("\nCtrl+C neste terminal para sair.\n")
    try:
        while game.alive():
            for f in feats:
                down = is_down(f["_vk"]) and all(
                    is_down(m) == (m in f["_mods"]) for m in MODS.values())
                if down and not f["_prev"]:
                    if not f.get("address"):
                        print("[%s] sem endereco em features.json" % f["name"])
                    elif f.get("mode") == "set":
                        apply_feature(game, f)
                        print("[%s] aplicado" % f["name"])
                    else:
                        f["_on"] = not f["_on"]
                        f["_locked"] = None
                        print("[%s] %s" % (f["name"], "LIGADO" if f["_on"] else "desligado"))
                f["_prev"] = down
                if f["_on"]:
                    apply_feature(game, f)
            time.sleep(0.03)
        print("Jogo fechado.")
    except KeyboardInterrupt:
        print("\nSaindo.")


# ------------------------------------------------------------------ scanner
SCAN_HELP = """Comandos:
  first <tipo> <valor>    primeira busca. Tipos: %s
  next <valor>            mantem os que agora valem <valor>
  changed | unchanged | inc | dec
  list                    mostra ate 30 candidatos
  set <n> <valor>         escreve no candidato n (para testar)
  near <n>                mostra os valores vizinhos do candidato n
  move <n> <desloc>       troca o candidato n pelo vizinho (ex.: move 0 +0x4)
  quit""" % ", ".join(TYPES)


def matches(cmd, cur, old, want):
    if cmd == "next":
        # float aparece arredondado na tela: aceita diferenca menor que 1
        return abs(cur - want) < 1 if isinstance(cur, float) else cur == want
    return {"changed": cur != old, "unchanged": cur == old,
            "inc": cur > old, "dec": cur < old}[cmd]


def first_scan(game, typ, value):
    size = struct.calcsize(TYPES[typ])
    pattern = struct.pack("<" + TYPES[typ], value)
    found = []
    for base, rsize in game.writable_regions():
        for pos in range(0, rsize, 64 * 1024 * 1024):
            chunk = game.read(base + pos, min(rsize - pos, 64 * 1024 * 1024))
            if not chunk:
                continue
            i = chunk.find(pattern)
            while i != -1:
                if i % size == 0:
                    found.append((base + pos + i, value))
                i = chunk.find(pattern, i + 1)
            if len(found) > 5_000_000:
                print("Candidatos demais; use um valor menos comum.")
                return []
    return found


def neighbors(game, addr, typ, span=0x20):
    """Valores ao redor de addr, como (deslocamento, valor)."""
    step = struct.calcsize(TYPES[typ])
    pairs = ((off, game.read_val(addr + off, typ)) for off in range(-span, span + 1, step))
    return [(off, val) for off, val in pairs if val is not None]


def run_scanner():
    game = wait_for_game()
    print(SCAN_HELP)
    cands, typ = [], "int32"
    while True:
        try:
            line = input("scan> ").split()
        except (EOFError, KeyboardInterrupt):
            return
        if not line:
            continue
        cmd = line[0].lower()
        try:
            if cmd == "quit":
                return
            elif cmd == "first":
                typ = line[1]
                cands = first_scan(game, typ, parse_value(typ, line[2]))
                print("%d candidatos" % len(cands))
            elif cmd in ("next", "changed", "unchanged", "inc", "dec"):
                want = parse_value(typ, line[1]) if cmd == "next" else None
                kept = []
                for addr, old in cands:
                    cur = game.read_val(addr, typ)
                    if cur is not None and matches(cmd, cur, old, want):
                        kept.append((addr, cur))
                cands = kept
                print("%d candidatos" % len(cands))
            elif cmd == "list":
                for i, (addr, _) in enumerate(cands[:30]):
                    off = addr - game.base
                    where = "modulo+0x%X" % off if 0 <= off < game.size else "heap"
                    print("  %2d  0x%X  valor=%s  (%s)" % (i, addr, game.read_val(addr, typ), where))
            elif cmd == "set":
                ok = game.write_val(cands[int(line[1])][0], typ, parse_value(typ, line[2]))
                print("ok" if ok else "falhou")
            elif cmd == "near":
                for off, val in neighbors(game, cands[int(line[1])][0], typ):
                    print("  %+#6x  %s" % (off, val))
            elif cmd == "move":
                i = int(line[1])
                addr = cands[i][0] + int(line[2], 0)
                cands[i] = (addr, game.read_val(addr, typ))
                print("  %2d  0x%X  valor=%s" % (i, addr, cands[i][1]))
            else:
                print(SCAN_HELP)
        except (IndexError, ValueError, KeyError, struct.error) as e:
            print("erro de uso:", e)


if __name__ == "__main__":
    if sys.platform != "win32":
        sys.exit("Somente Windows.")
    load_windows()
    if sys.argv[1:2] == ["scan"]:
        run_scanner()
    else:
        run_trainer()
