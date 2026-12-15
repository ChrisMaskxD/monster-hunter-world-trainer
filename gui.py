"""Janela do trainer (Portugues/English). Uso: python gui.py   (somente OFFLINE)."""
import ctypes
import ctypes.wintypes as wt
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import time
import tkinter as tk

import cheats as c
import trainer as t

HERE = t.app_dir()                                  # ao lado do .exe, se compilado
SETTINGS = os.path.join(HERE, "janela.json")        # tema e idioma escolhidos
IMAGES = os.path.join(HERE, "imagens")              # feitas por preparar_imagens.ps1
PREPARE = os.path.join(t.resource_dir(), "preparar_imagens.ps1")
OWN_ICON = os.path.join(t.resource_dir(), "recursos", "icone.png")   # desenho proprio

# Forja = menus escuros do jogo (moldura bronze, titulos verde-agua, selecao verde).
# Pergaminho = anotacoes do cacador (papel, tinta marrom).
THEMES = {
    "dark": dict(bg="#0d0b09", card="#16120e", hover="#1e1913", border="#4a3a27",
                 gold="#c39a5c", fg="#ece4d4", dim="#9d917e", faint="#4f463b",
                 accent="#eba43c", teal="#6fcac3", select="#8fd650", ok="#7cc84a",
                 bad="#d9473c", track="#2a231b", field="#0a0806", chip="#1f1a14"),
    "light": dict(bg="#d8c9a8", card="#efe3c8", hover="#e6d6b4", border="#a8895a",
                  gold="#8a6630", fg="#2b2116", dim="#665640", faint="#ab9a7b",
                  accent="#a8441b", teal="#2a6c67", select="#4e8a2a", ok="#4e8a2a",
                  bad="#b0352b", track="#d7c6a2", field="#f8f1e0", chip="#e3d4b3"),
}
SERIF = "Palatino Linotype"
FONT = ("Segoe UI", 9)
FONT_SMALL = ("Segoe UI", 8)
FONT_SMALL_BOLD = ("Segoe UI Semibold", 8)
FONT_KEY = ("Consolas", 8)
FONT_SECTION = (SERIF, 12, "bold")
FONT_SUB = (SERIF, 10, "bold")
FONT_TITLE = (SERIF, 22, "bold")
HEADER_H = 170

TEXT = {
    "pt": {"sections": ("Caçador", "Extras e progresso", "Armas"),
           "subtitle": "%d de %d opções disponíveis",
           "wait": "Abra o Monster Hunter: World...",
           "ok": "Conectado ao jogo  ·  processo %d", "offline": "Use somente OFFLINE.",
           "note": "Opções \"em breve\" ainda não estão disponíveis.", "apply": "APLICAR",
           "soon": "em breve", "count": ("%d ligada", "%d ligadas"),
           "dark": "Forja", "light": "Pergaminho",
           "hints": (("Clique", "ligar / desligar"), ("Tecla", "atalho dentro do jogo")),
           "monsters": "Monstros", "none": "nenhum monstro no mapa",
           "off": "ligue \"Mostrar vida do monstro\" para ver",
           "set": "%s: alterado para %d", "fail": "Não consegui alterar. Carregue o seu personagem.",
           "nobackup": "Save não encontrado: não fiz cópia nem alterei.",
           "confirm": "Vai mudar muitos itens. Aperte de novo em 5 segundos para confirmar.",
           "items": "%d itens do baú aumentados para %d",
           "name": "Nome alterado para %s. Salve o jogo e volte ao menu para ver.",
           "badname": "Nome inválido (1 a 16 letras) ou personagem não carregado.",
           "denied": "Sem acesso ao jogo. Abra o trainer como Administrador."},
    "en": {"sections": ("Hunter", "Extras & progress", "Weapons"),
           "subtitle": "%d of %d options available",
           "wait": "Start Monster Hunter: World...",
           "ok": "Attached to the game  ·  process %d", "offline": "Use OFFLINE only.",
           "note": "\"Soon\" options are not available yet.", "apply": "APPLY",
           "soon": "soon", "count": ("%d on", "%d on"),
           "dark": "Forge", "light": "Parchment",
           "hints": (("Click", "toggle on / off"), ("Key", "in-game hotkey")),
           "monsters": "Monsters", "none": "no monster on the map",
           "off": "turn on \"Show Monster Health\" to see",
           "set": "%s: set to %d", "fail": "Could not edit. Load your character first.",
           "nobackup": "Save file not found: no backup made, nothing changed.",
           "confirm": "This changes many items. Press again within 5 seconds to confirm.",
           "items": "%d item box entries raised to %d",
           "name": "Name changed to %s. Save and return to the menu to see it.",
           "badname": "Invalid name (1 to 16 letters) or character not loaded.",
           "denied": "No access to the game. Run the trainer as Administrator."},
}

# tipo -> (deslocamento no save, limite, valor inicial da caixa)
EDITS = {"zenny": (0x94, c.MAX_ZENNY, c.MAX_ZENNY), "points": (0x98, c.MAX_POINTS, c.MAX_POINTS),
         "items": (None, c.MAX_ITEMS, 999), "name": (None, None, ""),
         "palico": (None, None, ""), "hr": (c.HR, c.MAX_RANK, ""), "mr": (c.MR, c.MAX_RANK, "")}
# tipo -> deslocamento do rank no save
RANKS = {"hr": c.HR, "mr": c.MR}
# tipo -> (ler nome atual, gravar nome)
NAMES = {"name": (c.read_name, c.set_name), "palico": (c.read_palico_name, c.set_palico_name)}


def backup_save():
    """Copia o save antes da primeira edicao de dinheiro. Devolve True se copiou."""
    saves = glob.glob(os.path.join(t.steam_dir(), "userdata", "*", "582010", "remote",
                                   "SAVEDATA1000"))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for n, path in enumerate(saves, 1):
        dest = os.path.join(HERE, "backup_save_" + stamp, "conta%d" % n)
        os.makedirs(dest, exist_ok=True)
        shutil.copy2(path, dest)
    return bool(saves)


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def mix(a, b, k):
    """Cor entre a e b (k de 0 a 1)."""
    a, b = int(a[1:], 16), int(b[1:], 16)
    out = 0
    for shift in (16, 8, 0):
        x, y = (a >> shift) & 255, (b >> shift) & 255
        out |= int(x + (y - x) * k) << shift
    return "#%06x" % out


def ease(k):
    return 1 - (1 - k) ** 3


def diamond(cv, x, y, r, **kw):
    return cv.create_polygon(x, y - r, x + r, y, x, y + r, x - r, y, **kw)


class Option:
    def __init__(self, spec):
        self.hotkey_text, self.hotkey, self.en, self.pt, self.effect, self.kind = spec
        self.mods, self.vk = t.parse_hotkey(self.hotkey)
        self.available = self.kind is not None
        self.on = self.was_down = False
        self.state = {}
        self.row = self.strip = self.chip = self.label = None
        self.entry = self.button = self.switch = self.tag = None
        self.hover = self.button_hover = self.button_flash = False


class Gem(tk.Canvas):
    """Indicador em forma de joia (como as decoracoes do jogo): acende ao ligar."""
    S = 22

    def __init__(self, parent, app):
        super().__init__(parent, width=self.S, height=self.S, highlightthickness=0, bd=0)
        self.app = app
        self.pos = 0.0
        m = self.S / 2
        self.ring = diamond(self, m, m, 10, fill="", width=1, state="hidden")
        self.outer = diamond(self, m, m, 8, width=1)
        self.inner = diamond(self, m, m, 3, width=0)

    def paint(self, bg):
        p, m = self.app.p, self.S / 2
        self.configure(bg=bg)
        self.itemconfigure(self.outer, fill=p["field"], outline=mix(p["border"], p["gold"], self.pos))
        r = 2.5 + 2.8 * self.pos
        self.coords(self.inner, m, m - r, m + r, m, m, m + r, m - r, m)
        self.itemconfigure(self.inner, fill=mix(p["faint"], p["accent"], self.pos))

    def slide(self, on, bg_of):
        start, end = self.pos, 1.0 if on else 0.0
        m = self.S / 2

        def frame(k):
            self.pos = start + (end - start) * ease(k)
            bg = bg_of()
            self.paint(bg)
            if on and k < 1:            # brilho que se espalha ao ligar
                r = 8 + 3 * k
                self.coords(self.ring, m, m - r, m + r, m, m, m + r, m - r, m)
                self.itemconfigure(self.ring, state="normal",
                                   outline=mix(self.app.p["accent"], bg, k))
            else:
                self.itemconfigure(self.ring, state="hidden")
        self.app.animate(("gem", id(self)), 10, frame)


class App:
    def __init__(self, root):
        self.root = root
        saved = load_settings()
        self.lang = saved.get("lang") if saved.get("lang") in TEXT else "pt"
        self.theme = saved.get("theme") if saved.get("theme") in THEMES else "dark"
        self.p = THEMES[self.theme]
        self.game = None
        self.next_try = self.next_monsters = 0.0
        self.backed_up = False
        self.message = self.shown_message = self.subtitle_text = ""
        self.options, self.cards, self.segments, self.painted, self.hints = [], [], [], [], []
        self.jobs = {}
        self.images = self.load_images()
        self.build()
        self.apply_theme()
        self.retext()
        self.prepare_images()

    IMAGE_NAMES = ("banner_dark", "banner_light", "logo", "icone32", "icone64")

    def load_images(self):
        images = {}
        for name in self.IMAGE_NAMES:
            try:
                images[name] = tk.PhotoImage(file=os.path.join(IMAGES, name + ".png"))
            except tk.TclError:
                pass                    # sem a imagem: a janela desenha no lugar
        try:
            images["own_icon"] = tk.PhotoImage(file=OWN_ICON)
        except tk.TclError:
            pass
        return images

    def set_icon(self):
        icons = [self.images[k] for k in ("icone64", "icone32") if k in self.images]
        icons = icons or [self.images[k] for k in ("own_icon",) if k in self.images]
        if icons:
            self.root.iconphoto(True, *icons)

    def prepare_images(self):
        """Primeira vez: gera as imagens a partir da arte que a Steam de quem usa ja tem.
        Roda em segundo plano; a janela troca para as imagens quando ficarem prontas."""
        self.image_job = None
        if all(k in self.images for k in self.IMAGE_NAMES) or not os.path.exists(PREPARE):
            return
        try:
            self.image_job = subprocess.Popen(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", PREPARE,
                 "-Saida", IMAGES, "-Steam", t.steam_dir()],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=0x08000000)                   # sem janela de console
        except OSError:
            return
        self.root.after(500, self.images_ready)

    def images_ready(self):
        if self.image_job.poll() is None:
            self.root.after(500, self.images_ready)
            return
        self.images = self.load_images()
        self.set_icon()
        self.draw_header()

    # -------------------------------------------------------------- efeitos
    def animate(self, key, steps, frame, ms=16):
        """Roda frame(0..1) em 'steps' quadros; troca a animacao anterior com a mesma chave."""
        old = self.jobs.pop(key, None)
        if old:
            self.root.after_cancel(old)

        def tick(n=1):
            frame(n / steps)
            if n < steps:
                self.jobs[key] = self.root.after(ms, tick, n + 1)
            else:
                self.jobs.pop(key, None)
        tick()

    def fade_in(self, low=0.0):
        try:
            self.root.attributes("-alpha", low)
        except tk.TclError:
            return
        self.animate("alpha", 10, lambda k: self.root.attributes("-alpha", low + (1 - low) * ease(k)))

    def pulse(self):
        """Bolinha de conexao pulsando enquanto espera o jogo (para quando conecta)."""
        self.jobs.pop("pulse", None)
        if self.game:
            self.conn_canvas.itemconfigure(self.conn_dot, fill=self.p["ok"])
            return
        k = (math.sin(time.time() * 4) + 1) / 2
        self.conn_canvas.itemconfigure(self.conn_dot, fill=mix(self.p["faint"], self.p["accent"], k))
        self.jobs["pulse"] = self.root.after(50, self.pulse)

    def titlebar(self):
        """Barra de titulo do Windows na cor do tema (Windows 11; em outros, ignora)."""
        try:
            user32, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
            user32.GetParent.restype = wt.HWND
            user32.GetParent.argtypes = [wt.HWND]
            user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND] + [ctypes.c_int] * 4 + [wt.UINT]
            dwm.DwmSetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
            hwnd = user32.GetParent(self.root.winfo_id())
            if not hwnd:
                return

            def colorref(hex_color):
                return ctypes.c_int(int(hex_color[5:7] + hex_color[3:5] + hex_color[1:3], 16))
            values = ((20, ctypes.c_int(self.theme == "dark")),        # modo escuro
                      (35, colorref(self.p["bg"])),                     # cor da barra
                      (36, colorref(self.p["fg"])),                     # cor do texto
                      (34, colorref(self.p["border"])))                 # cor da borda
            for attr, value in values:
                dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), 4)
            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x27)       # redesenha a moldura
        except (OSError, AttributeError, tk.TclError):
            pass

    # -------------------------------------------------------------- janela
    def reg(self, widget, **roles):
        """Guarda quais cores do tema o widget usa (bg="card", fg="dim"...)."""
        self.painted.append((widget, roles))
        return widget

    def build(self):
        root = self.root
        root.title("Monster Hunter: World - Trainer")
        self.set_icon()

        # cabecalho: arte do jogo + logo + controles
        self.header = tk.Canvas(root, height=HEADER_H, highlightthickness=0, bd=0)
        self.header.pack(fill="x")
        self.header.bind("<Configure>", lambda e: self.draw_header())
        controls = self.reg(tk.Frame(self.header, highlightthickness=1), bg="card",
                            highlightbackground="border")
        self.controls_item = self.header.create_window(0, 18, anchor="ne", window=controls)
        pill = self.reg(tk.Frame(controls), bg="card")
        pill.pack(side="left")
        self.conn_canvas = self.reg(tk.Canvas(pill, width=10, height=10, highlightthickness=0),
                                    bg="card")
        self.conn_canvas.pack(side="left", padx=(10, 6), pady=6)
        self.conn_dot = diamond(self.conn_canvas, 5, 5, 4, width=0)
        self.conn_label = self.reg(tk.Label(pill, font=FONT_SMALL_BOLD), bg="card", fg="fg")
        self.conn_label.pack(side="left", padx=(0, 10))
        for codes, current, choose in ((("pt", "en"), lambda: self.lang, self.choose_lang),
                                       (("dark", "light"), lambda: self.theme, self.choose_theme)):
            self.reg(tk.Frame(controls, width=1), bg="border").pack(side="left", fill="y")
            labels = self.segmented(controls, codes, current, choose)
            if "dark" in labels:
                self.theme_labels = labels
            else:
                labels["pt"].configure(text="PT")
                labels["en"].configure(text="EN")

        body = self.reg(tk.Frame(root), bg="bg")
        body.pack(fill="both", expand=True, padx=16)
        for number, column in enumerate(c.COLUMNS):
            card = self.reg(tk.Frame(body, highlightthickness=1), bg="card",
                            highlightbackground="border")
            card.grid(row=0, column=number, sticky="nsew", padx=(0 if number == 0 else 10, 0))
            body.grid_columnconfigure(number, weight=1)
            banner = self.reg(tk.Canvas(card, height=40, highlightthickness=0), bg="card")
            banner.pack(fill="x", pady=(6, 0))
            rows = self.reg(tk.Frame(card), bg="card")
            rows.pack(fill="x", padx=8, pady=(2, 8))
            opts = [Option(spec) for spec in column]
            for opt in opts:
                self.add_row(rows, opt)
            info = {"index": number, "canvas": banner, "opts": opts, "corners": []}
            banner.bind("<Configure>", lambda e, i=info: self.draw_banner(i))
            for relx, rely, anchor in ((0, 0, "nw"), (1, 0, "ne"), (0, 1, "sw"), (1, 1, "se")):
                corner = tk.Canvas(card, width=12, height=12, highlightthickness=0, bd=0)
                corner.place(relx=relx, rely=rely, anchor=anchor)
                info["corners"].append((corner, anchor))
            self.cards.append(info)
            if number == 2:
                self.monster_banner = self.reg(tk.Canvas(card, height=34, highlightthickness=0),
                                               bg="card")
                self.monster_banner.pack(fill="x", pady=(8, 0))
                self.monster_banner.bind("<Configure>", lambda e: self.draw_monster_banner())
                self.monster_canvas = self.reg(tk.Canvas(card, height=150, highlightthickness=0),
                                               bg="card")
                self.monster_canvas.pack(fill="x", padx=16, pady=(4, 14))

        foot = self.reg(tk.Frame(root), bg="bg")
        foot.pack(fill="x", padx=16, pady=(10, 12))
        for _ in range(2):
            key = tk.Label(foot, font=FONT_SMALL_BOLD, padx=6, highlightthickness=1)
            key.pack(side="left", padx=(0, 5))
            text = self.reg(tk.Label(foot, font=FONT_SMALL), bg="bg", fg="dim")
            text.pack(side="left", padx=(0, 16))
            self.hints.append((key, text))
        self.note = self.reg(tk.Label(foot, font=FONT_SMALL), bg="bg", fg="faint")
        self.note.pack(side="right")
        self.message_label = self.reg(tk.Label(foot, font=FONT, anchor="w"), bg="bg", fg="fg")
        self.message_label.pack(side="left", fill="x", expand=True)

    def segmented(self, parent, codes, current, choose):
        """Botoes lado a lado (um escolhido), como PT|EN e Forja|Pergaminho."""
        labels = {}
        for code in codes:
            lab = tk.Label(parent, font=FONT_SMALL_BOLD, padx=10, pady=4, cursor="hand2")
            lab.pack(side="left")
            lab.bind("<Button-1>", lambda e, k=code: choose(k))
            lab.bind("<Enter>", lambda e, w=lab, k=code: current() != k and
                     w.configure(fg=self.p["fg"]))
            lab.bind("<Leave>", lambda e: self.paint_segments())
            labels[code] = lab
        self.segments.append((labels, current))
        return labels

    def make_entry(self, parent, width):
        return tk.Entry(parent, width=width, relief="flat", bd=2, highlightthickness=1,
                        justify="center", font=FONT)

    def add_row(self, parent, opt):
        self.options.append(opt)
        row = opt.row = tk.Frame(parent, highlightthickness=1)
        row.pack(fill="x", pady=1)
        row.grid_columnconfigure(3, weight=1)
        opt.strip = tk.Frame(row, width=3, height=22)
        opt.strip.grid(row=0, column=0, sticky="ns")
        opt.chip = tk.Label(row, text=opt.hotkey_text, font=FONT_KEY, width=11,
                            highlightthickness=1)
        opt.chip.grid(row=0, column=1, padx=(7, 10), pady=3)
        opt.label = tk.Label(row, font=FONT, anchor="w")
        opt.label.grid(row=0, column=2, sticky="w")
        if opt.kind in EDITS:
            opt.entry = self.make_entry(row, 16 if opt.kind in NAMES else 10)
            opt.entry.insert(0, str(EDITS[opt.kind][2]))
            opt.entry.grid(row=0, column=4, padx=(8, 0))
            opt.button = tk.Label(row, font=FONT_SMALL_BOLD, padx=8, pady=1, cursor="hand2",
                                  highlightthickness=1)
            opt.button.grid(row=0, column=5, padx=(6, 6))
            opt.button.bind("<Button-1>", lambda e, o=opt: self.press(o))
            opt.button.bind("<Enter>", lambda e, o=opt: self.button_hover(o, True))
            opt.button.bind("<Leave>", lambda e, o=opt: self.button_hover(o, False))
        else:
            if opt.hotkey in c.VALUES:
                opt.entry = self.make_entry(row, 5)
                opt.entry.insert(0, str(c.VALUES[opt.hotkey][0]))
                opt.entry.grid(row=0, column=4, padx=(8, 0))
            if opt.available:
                opt.switch = Gem(row, self)
                opt.switch.grid(row=0, column=5, padx=(8, 6))
                for widget in (row, opt.strip, opt.chip, opt.label, opt.switch):
                    widget.configure(cursor="hand2")
                    widget.bind("<Button-1>", lambda e, o=opt: self.activate(o))
            else:
                opt.tag = tk.Label(row, font=(SERIF, 8, "italic"))
                opt.tag.grid(row=0, column=5, padx=(8, 8))
        if opt.available:
            row.bind("<Enter>", lambda e, o=opt: self.row_hover(o))
            row.bind("<Leave>", lambda e, o=opt: self.row_hover(o))

    def row_hover(self, opt):
        """Realce da linha sob o mouse (sair para um filho da linha nao conta)."""
        x, y = self.root.winfo_pointerxy()
        r = opt.row
        inside = (r.winfo_rootx() <= x < r.winfo_rootx() + r.winfo_width() and
                  r.winfo_rooty() <= y < r.winfo_rooty() + r.winfo_height())
        if inside != opt.hover:
            opt.hover = inside
            self.row_paint(opt)

    def button_hover(self, opt, on):
        opt.button_hover = on
        self.row_paint(opt)

    def row_bg(self, opt):
        return self.p["hover"] if opt.hover and opt.available else self.p["card"]

    def row_paint(self, opt):
        p, bg = self.p, self.row_bg(opt)
        edge = p["select"] if opt.hover and opt.available else p["card"]   # selecao verde do jogo
        opt.row.configure(bg=bg, highlightbackground=edge, highlightcolor=edge)
        opt.strip.configure(bg=p["accent"] if opt.on else bg)
        key_fg = p["accent"] if opt.on else p["fg"] if opt.available else p["faint"]
        opt.chip.configure(bg=p["chip"], fg=key_fg,
                           highlightbackground=p["gold"] if opt.on else p["border"])
        opt.label.configure(bg=bg, fg=p["fg"] if opt.available else p["faint"])
        if opt.entry:
            opt.entry.configure(bg=p["field"], fg=p["accent"], insertbackground=p["fg"],
                                highlightbackground=p["border"], highlightcolor=p["select"],
                                selectbackground=p["accent"], selectforeground=p["card"])
        if opt.switch:
            opt.switch.paint(bg)
        if opt.tag:
            opt.tag.configure(bg=bg, fg=p["faint"])
        if opt.button:
            strong = opt.button_hover or opt.button_flash
            opt.button.configure(bg=p["gold"] if strong else p["chip"],
                                 fg=p["card"] if strong else p["gold"],
                                 highlightbackground=p["gold"])

    def paint_segments(self):
        for labels, current in self.segments:
            for code, lab in labels.items():
                chosen = code == current()
                lab.configure(bg=self.p["chip"] if chosen else self.p["card"],
                              fg=self.p["teal"] if chosen else self.p["dim"])

    def paint_corners(self):
        p = self.p
        for card in self.cards:
            for corner, anchor in card["corners"]:
                corner.delete("all")
                corner.configure(bg=p["card"])
                x = 1 if "w" in anchor else 10
                y = 1 if "n" in anchor else 10
                dx, dy = (1 if x == 1 else -1), (1 if y == 1 else -1)
                corner.create_line(x, y + 9 * dy, x, y, x + 9 * dx, y, fill=p["gold"], width=2)
                diamond(corner, x + 4 * dx, y + 4 * dy, 2, fill=p["gold"], width=0)

    def title_line(self, cv, w, y, title, font, color, count=""):
        """Titulo centralizado com linha e losangos, como 'Required Materials' no jogo."""
        p = self.p
        cv.delete("all")
        item = cv.create_text(w / 2, y, text=title, font=font, fill=color)
        x0, _, x1, _ = cv.bbox(item)
        line_y = y + 15
        cv.create_line(18, line_y, w - 18, line_y, fill=p["border"])
        for x in (x0 - 12, x1 + 12):
            cv.create_line(x, y, 18 if x < w / 2 else w - 18, y, fill=p["border"])
            diamond(cv, x, y, 3, fill=p["gold"], width=0)
        diamond(cv, w / 2, line_y, 4, fill=p["card"], outline=p["gold"])
        if count:
            cv.create_text(w - 22, line_y + 1, anchor="e", text=" " + count + " ",
                           font=FONT_SMALL_BOLD, fill=p["accent"])

    def draw_banner(self, card):
        cv = card["canvas"]
        n = sum(o.on for o in card["opts"])
        text = TEXT[self.lang]
        count = (text["count"][n != 1] % n) if n else ""
        self.title_line(cv, max(cv.winfo_width(), 200), 14,
                        text["sections"][card["index"]], FONT_SECTION, self.p["teal"])
        if count:
            w = max(cv.winfo_width(), 200)
            item = cv.create_text(w - 22, 34, anchor="e", text=count, font=FONT_SMALL_BOLD,
                                  fill=self.p["accent"])
            x0, y0, x1, y1 = cv.bbox(item)
            back = cv.create_rectangle(x0 - 6, y0, x1 + 6, y1, fill=self.p["card"], width=0)
            cv.tag_lower(back, item)

    def draw_monster_banner(self):
        cv = self.monster_banner
        self.title_line(cv, max(cv.winfo_width(), 200), 12, TEXT[self.lang]["monsters"],
                        FONT_SECTION, self.p["teal"])

    def draw_header(self):
        cv, p = self.header, self.p
        cv.configure(bg=p["bg"])
        cv.delete("deco")
        w, h = max(cv.winfo_width(), 400), HEADER_H
        banner = self.images.get("banner_" + self.theme)
        if banner:
            cv.create_image(w / 2, h, anchor="s", image=banner, tags="deco")
        else:
            for i in range(30):
                cv.create_rectangle(0, h * i / 30, w, h * (i + 1) / 30 + 1, width=0, tags="deco",
                                    fill=mix("#3a1a12" if self.theme == "dark" else "#c2a878",
                                             p["bg"], i / 29))
        logo = self.images.get("logo")
        if logo:
            cv.create_image(22, 4, anchor="nw", image=logo, tags="deco")
            center = 22 + logo.width() / 2
        else:
            cv.create_text(28, 60, anchor="w", text="MONSTER HUNTER: WORLD", font=FONT_TITLE,
                           fill="#f2ece0", tags="deco")
            center = 210
        sub = cv.create_text(center, 146, text="T R A I N E R", font=FONT_SUB, fill=p["gold"],
                             tags="deco")
        x0, _, x1, _ = cv.bbox(sub)
        for x, end in ((x0 - 10, x0 - 60), (x1 + 10, x1 + 60)):
            cv.create_line(x, 146, end, 146, fill=p["gold"], tags="deco")
            diamond(cv, end, 146, 2, fill=p["gold"], width=0, tags="deco")
        cv.create_text(w - 18, 146, anchor="e", text=self.subtitle_text, font=FONT_SMALL,
                       fill=p["dim"], tags="deco")
        cv.create_line(16, h - 2, w - 16, h - 2, fill=p["border"], tags="deco")
        diamond(cv, w / 2, h - 2, 4, fill=p["bg"], outline=p["gold"], tags="deco")
        cv.tag_lower("deco")
        cv.coords(self.controls_item, w - 16, 16)

    def paint_badges(self):
        for card in self.cards:
            self.draw_banner(card)

    def apply_theme(self):
        self.p = p = THEMES[self.theme]
        self.root.configure(bg=p["bg"])
        for widget, roles in self.painted:
            widget.configure(**{k: p[v] for k, v in roles.items()})
        for opt in self.options:
            self.row_paint(opt)
        for key, _ in self.hints:
            key.configure(bg=p["chip"], fg=p["fg"], highlightbackground=p["gold"])
        self.paint_segments()
        self.paint_corners()
        self.paint_badges()
        self.draw_monster_banner()
        if self.game:
            self.conn_canvas.itemconfigure(self.conn_dot, fill=p["ok"])
        self.update_monsters()
        self.titlebar()

    def choose_theme(self, theme):
        if theme == self.theme:
            return
        self.theme = theme
        self.apply_theme()
        self.draw_header()
        self.fade_in(0.82)
        self.save_settings()

    def choose_lang(self, lang):
        if lang == self.lang:
            return
        self.lang = lang
        self.retext()
        self.paint_segments()
        self.save_settings()

    def save_settings(self):
        try:
            with open(SETTINGS, "w", encoding="utf-8") as f:
                json.dump({"theme": self.theme, "lang": self.lang}, f)
        except OSError:
            pass

    def retext(self):
        text = TEXT[self.lang]
        for opt in self.options:
            opt.label.configure(text=opt.pt if self.lang == "pt" else opt.en)
            if opt.button:
                opt.button.configure(text=text["apply"])
            if opt.tag:
                opt.tag.configure(text=text["soon"])
        for code, lab in self.theme_labels.items():
            lab.configure(text=text[code])
        for (key, label), (key_text, hint) in zip(self.hints, text["hints"]):
            key.configure(text=key_text)
            label.configure(text=hint)
        self.subtitle_text = text["subtitle"] % (
            sum(o.available for o in self.options), len(self.options))
        self.note.configure(text=text["note"] + "  " + text["offline"])
        self.draw_header()
        self.draw_monster_banner()
        self.paint_badges()
        self.update_monsters()
        self.message = ""
        self.show_status()

    def show_status(self):
        text = TEXT[self.lang]
        self.conn_label.configure(text=text["ok"] % self.game.pid if self.game else text["wait"])
        if self.game:
            self.conn_canvas.itemconfigure(self.conn_dot, fill=self.p["ok"])
        elif "pulse" not in self.jobs:
            self.pulse()
        if self.message != self.shown_message:
            self.shown_message = self.message
            self.message_label.configure(text=self.message)
            if self.message:        # mensagem nova acende e volta a cor normal
                self.animate("message", 25, lambda k: self.message_label.configure(
                    fg=mix(self.p["accent"], self.p["fg"], ease(k))), ms=40)

    def set_on(self, opt, on):
        if opt.on and not on and self.game and opt.hotkey in c.UNDO:
            c.UNDO[opt.hotkey](self.game, opt.state)
        opt.on = on
        opt.state = {}
        if on and opt.entry is not None and opt.hotkey in c.VALUES:
            default, low, high = c.VALUES[opt.hotkey]
            try:
                value = float(opt.entry.get().replace(",", "."))
            except ValueError:
                value = default
            value = min(max(value, low), high)
            opt.entry.delete(0, "end")
            opt.entry.insert(0, str(value))
            opt.state["value"] = value
        self.row_paint(opt)
        if opt.switch:
            opt.switch.slide(on, lambda: self.row_bg(opt))
        self.paint_badges()

    # -------------------------------------------------------------- acoes
    def press(self, opt):
        """Clique no APLICAR: pisca o botao e aplica."""
        opt.button_flash = True
        self.row_paint(opt)

        def release():
            opt.button_flash = False
            self.row_paint(opt)
        self.root.after(140, release)
        self.activate(opt)

    def activate(self, opt):
        if not self.game or not opt.available:
            return
        if opt.kind == "toggle":
            if not opt.on and opt.hotkey in c.SAVE_TOGGLES and not self.make_backup():
                self.message = TEXT[self.lang]["nobackup"]
                self.show_status()
                return
            self.set_on(opt, not opt.on)
        else:
            self.edit_value(opt)

    def edit_value(self, opt):
        text = TEXT[self.lang]
        offset, limit, _ = EDITS[opt.kind]
        if opt.kind in NAMES:
            if not self.make_backup():
                self.message = text["nobackup"]
            elif NAMES[opt.kind][1](self.game, opt.entry.get()):
                self.message = text["name"] % opt.entry.get().strip()
            else:
                self.message = text["badname"]
            self.show_status()
            return
        try:
            value = min(max(int(opt.entry.get().replace(".", "")), 0), limit)
        except ValueError:
            return
        if opt.kind == "items" and time.time() - opt.state.get("asked", 0) > 5:
            opt.state["asked"] = time.time()
            self.message = text["confirm"]
            self.show_status()
            return
        opt.state = {}
        if not self.make_backup():
            self.message = text["nobackup"]
        elif opt.kind == "items":
            changed = c.set_item_box(self.game, value)
            self.message = text["fail"] if changed is None else text["items"] % (changed, value)
        elif opt.kind in RANKS:
            ok = c.set_rank(self.game, RANKS[opt.kind], value)
            name = opt.pt if self.lang == "pt" else opt.en
            self.message = text["set"] % (name, value) if ok else text["fail"]
        elif c.set_currency(self.game, offset, value, limit):
            name = opt.pt if self.lang == "pt" else opt.en
            self.message = text["set"] % (name, value)
        else:
            self.message = text["fail"]
        self.show_status()

    def make_backup(self):
        """Copia o save uma vez por sessao, antes da primeira edicao."""
        if not self.backed_up:
            try:
                self.backed_up = backup_save()
            except OSError:
                self.backed_up = False
        return self.backed_up

    # -------------------------------------------------------------- ciclo
    def hotkeys_allowed(self):
        """So com o jogo ou o trainer na frente, e sem digitar em uma caixa."""
        window = t.u32.GetForegroundWindow()
        pid = wt.DWORD()
        t.u32.GetWindowThreadProcessId(window, ctypes.byref(pid))
        if pid.value == self.game.pid:
            return True
        return pid.value == os.getpid() and not isinstance(self.root.focus_get(), tk.Entry)

    def detach(self):
        for opt in self.options:
            if opt.on:
                self.set_on(opt, False)
        self.game = None
        self.show_status()

    def connect(self):
        if time.time() < self.next_try:
            return
        self.next_try = time.time() + 1.0
        game = t.Game()
        try:
            attached = game.attach()
        except SystemExit:
            self.message = TEXT[self.lang]["denied"]
            attached = False
        if attached:
            self.game, self.message = game, ""
        self.show_status()
        self.fill_name()

    def fill_name(self):
        """Mostra o nome atual na caixa, se ela estiver vazia."""
        for opt in self.options:
            if opt.kind in NAMES and self.game and not opt.entry.get():
                name = NAMES[opt.kind][0](self.game)
                if name:
                    opt.entry.insert(0, name)
            if opt.kind in RANKS and self.game and not opt.entry.get():
                rank = c.read_rank(self.game, RANKS[opt.kind])
                if rank:
                    opt.entry.insert(0, str(rank))

    def step(self):
        if not self.game:
            self.connect()
            return
        if not self.game.alive():
            self.detach()
            return
        allowed = self.hotkeys_allowed()
        for opt in self.options:
            down = t.is_down(opt.vk) and all(t.is_down(m) == (m in opt.mods)
                                             for m in t.MODS.values())
            if down and not opt.was_down and allowed:
                self.activate(opt)
            opt.was_down = down
            if opt.on:
                opt.effect(self.game, opt.state)
        if time.time() >= self.next_monsters:
            self.next_monsters = time.time() + 0.5
            self.update_monsters()

    def update_monsters(self):
        """Barras de vida dos monstros (redesenhadas a cada meio segundo)."""
        p, text, cv = self.p, TEXT[self.lang], self.monster_canvas
        cv.delete("all")
        shown = self.game and any(o.on and o.effect is c.show_monsters for o in self.options)
        if not shown:
            cv.create_text(0, 8, anchor="w", text=text["off"], fill=p["faint"], font=FONT_SMALL)
            return
        found = c.monsters(self.game)[:5]
        if not found:
            cv.create_text(0, 8, anchor="w", text=text["none"], fill=p["dim"], font=FONT_SMALL)
            return
        width = max(cv.winfo_width(), 200)
        for n, (code, hp, top, _) in enumerate(found):
            y = n * 29
            share = max(0.0, min(hp / top, 1.0)) if top else 0.0
            color = p["ok"] if share > 0.5 else p["accent"] if share > 0.25 else p["bad"]
            diamond(cv, 4, y + 7, 3, fill=p["gold"], width=0)
            cv.create_text(12, y + 7, anchor="w", text=str(code), fill=p["fg"], font=FONT_SMALL_BOLD)
            cv.create_text(width, y + 7, anchor="e", fill=p["dim"], font=FONT_SMALL,
                           text="%d / %d  (%d%%)" % (hp, top, 100 * share))
            # barra inclinada, como a vida no canto da tela do jogo
            x0, x1, top_y, bottom_y = 2, width - 2, y + 16, y + 24
            cv.create_polygon(x0 + 4, top_y, x1, top_y, x1 - 4, bottom_y, x0, bottom_y,
                              fill=p["field"], outline=p["border"])
            if share > 0:
                fill_x = x0 + 1 + (x1 - x0 - 2) * share
                cv.create_polygon(x0 + 5, top_y + 1, fill_x, top_y + 1, fill_x - 3, bottom_y - 1,
                                  x0 + 1, bottom_y - 1, fill=color, width=0)

    def loop(self):
        try:
            self.step()
        finally:
            self.root.after(30, self.loop)


def main():
    t.load_windows()
    t.u32.GetForegroundWindow.restype = wt.HWND
    t.u32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    root = tk.Tk()
    app = App(root)
    if "--selftest" in sys.argv:
        root.update()
        size = (root.winfo_reqwidth(), root.winfo_reqheight())
        first = next(o for o in app.options if o.switch)
        for theme in ("light", "dark"):         # troca de tema e liga/desliga sem erro
            app.theme = theme
            app.apply_theme()
            app.draw_header()
            app.set_on(first, True)
            app.set_on(first, False)
            root.update()
        print("janela: %dx%d, tela: %dx%d, opcoes: %d, disponiveis: %d, imagens: %d" % (
            size + (root.winfo_screenwidth(), root.winfo_screenheight(), len(app.options),
                    sum(o.available for o in app.options), len(app.images))))
        root.destroy()
        return

    def close():
        """Fechar no X desliga tudo antes (o patch de codigo volta ao original)."""
        if app.game:
            app.detach()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    root.update_idletasks()
    root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())
    app.titlebar()
    app.fade_in()
    app.loop()
    root.mainloop()


if __name__ == "__main__":
    main()
