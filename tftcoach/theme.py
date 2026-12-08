"""Couleurs, polices, mise à l'échelle et icônes de l'interface."""

import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFont, ImageTk

from . import assets

RESOURCES = Path(__file__).resolve().parent / "resources"

BG = "#0f1115"
PANEL = "#151820"
CARD = "#1b1f28"
CARD_HOVER = "#212634"
BORDER = "#2a2f3b"
FG = "#e9eaee"
MUTED = "#8b91a1"
GOLD = "#f0c05a"
LINK = "#7aa7ff"
GOOD, MID, BAD = "#5cc98a", "#e2c35a", "#e0735a"

TIER_COLORS = {"S": "#ff6b6b", "A": "#ffa94d", "B": "#ffd43b", "C": "#8b91a1"}
COST_COLORS = {1: "#9aa0a6", 2: "#2fbf71", 3: "#3a8ee6", 4: "#b65fe0", 5: "#f0b429"}
TRAIT_COLORS = {1: "#a8735c", 2: "#9fb2bf", 3: "#e2b13c", 4: "#c49cf2", 5: "#c49cf2"}

_scale = 1.0
FONTS: dict[str, tuple] = {}


def enable_dpi_awareness():
    """Texte net sur les écrans à 125 %/150 % (à appeler avant de créer la fenêtre)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TFTCoach.App")
    except Exception:
        pass


def S(v: float) -> int:
    """Convertit une taille pensée pour un écran à 100 % en pixels réels."""
    return max(1, int(round(v * _scale)))


def init(root: tk.Tk):
    global _scale
    _scale = max(1.0, root.winfo_fpixels("1i") / 96)
    FONTS.update({
        "tiny": ("Segoe UI", 8),
        "small": ("Segoe UI", 9),
        "body": ("Segoe UI", 10),
        "bold": ("Segoe UI Semibold", 10),
        "title": ("Segoe UI Semibold", 12),
        "h1": ("Segoe UI Semibold", 15),
        "big": ("Segoe UI Semibold", 22),
    })
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Vertical.TScrollbar", background=CARD, troughcolor=BG, bordercolor=BG,
                    arrowcolor=MUTED, lightcolor=CARD, darkcolor=CARD, gripcount=0,
                    arrowsize=S(10))
    style.map("Vertical.TScrollbar", background=[("active", BORDER)])
    style.configure("Gold.Horizontal.TProgressbar", background=GOLD, troughcolor=CARD,
                    bordercolor=BG, lightcolor=GOLD, darkcolor=GOLD, thickness=S(6))
    style.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=FG,
                    arrowcolor=FG, bordercolor=BORDER, lightcolor=CARD, darkcolor=CARD,
                    selectbackground=CARD, selectforeground=FG)
    style.map("TCombobox", fieldbackground=[("readonly", CARD)],
              foreground=[("readonly", FG)], selectbackground=[("readonly", CARD)])
    root.option_add("*TCombobox*Listbox.background", CARD)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", BORDER)


def set_window_icon(win: tk.Misc):
    try:
        win.iconbitmap(default=str(RESOURCES / "tftcoach.ico"))
    except tk.TclError:
        pass


def place_color(p: float) -> str:
    return GOLD if p <= 1 else GOOD if p <= 4 else BAD


def comp_color(avg: float) -> str:
    return GOOD if avg <= 4.0 else MID if avg <= 4.5 else BAD


# =========================================================================== icônes

def _font(size: int):
    try:
        return ImageFont.truetype("seguisb.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _rounded(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.width - 1, img.height - 1],
                                           radius=radius, fill=255)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


class Icons:
    """Fabrique et garde en mémoire les images Tk (sinon Tk les efface)."""

    def __init__(self):
        self._cache: dict[tuple, ImageTk.PhotoImage] = {}
        self._placeholders: set[tuple] = set()
        # images remplacées mais peut-être encore affichées : Tk les effacerait sinon
        self._retired: list[ImageTk.PhotoImage] = []

    def clear(self):
        """Oublie les images de remplacement pour lesquelles une vraie icône existe peut-être."""
        for key in self._placeholders:
            if key in self._cache:
                self._retired.append(self._cache.pop(key))
        self._placeholders.clear()

    def _photo(self, key, build):
        if key not in self._cache:
            self._building = key
            self._cache[key] = ImageTk.PhotoImage(build())
        return self._cache[key]

    def _source(self, api: str, px: int) -> Image.Image | None:
        f = assets.icon_file(api)
        if not f.exists():
            return None
        try:
            return Image.open(f).convert("RGBA").resize((px, px), Image.LANCZOS)
        except Exception:
            return None

    def _placeholder(self, api: str, px: int, color: str) -> Image.Image:
        self._placeholders.add(self._building)
        img = Image.new("RGBA", (px, px), color)
        d = ImageDraw.Draw(img)
        letter = assets.name(api)[:1].upper() or "?"
        f = _font(int(px * 0.45))
        d.text((px / 2, px / 2), letter, font=f, fill=FG, anchor="mm")
        return img

    def unit(self, api: str, size: int, highlight: bool = False):
        """Portrait de champion avec bordure de la couleur de son coût."""
        px = S(size)

        def build():
            border = max(2, px // 16)
            color = COST_COLORS.get(assets.cost(api) or 0, BORDER)
            inner = px - 2 * border
            src = self._source(api, inner) or self._placeholder(api, inner, CARD_HOVER)
            img = Image.new("RGBA", (px, px), color)
            img.paste(_rounded(src, max(2, inner // 7)), (border, border),
                      _rounded(src, max(2, inner // 7)))
            img = _rounded(img, max(3, px // 6))
            if highlight:  # petite couronne dorée pour le carry
                d = ImageDraw.Draw(img)
                r = max(4, px // 6)
                d.ellipse([px - 2 * r - 1, 0, px - 1, 2 * r], fill=GOLD, outline=BG)
                d.text((px - r - 1, r), "★", font=_font(int(r * 1.5)), fill=BG, anchor="mm")
            return img

        return self._photo(("unit", api, px, highlight), build)

    def item(self, api: str, size: int):
        px = S(size)

        def build():
            src = self._source(api, px) or self._placeholder(api, px, BORDER)
            return _rounded(src, max(2, px // 6))

        return self._photo(("item", api, px), build)

    def trait(self, api: str, style: int, size: int):
        """Icône de synergie sur un hexagone coloré (bronze, argent, or, prismatique)."""
        px = S(size)

        def build():
            import math
            img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            c = px / 2
            pts = [(c + c * 0.98 * math.cos(math.radians(60 * i - 90)),
                    c + c * 0.98 * math.sin(math.radians(60 * i - 90))) for i in range(6)]
            d.polygon(pts, fill=TRAIT_COLORS.get(style, BORDER))
            src = self._source(api, int(px * 0.62))
            if src is not None:
                alpha = src.convert("LA").split()[-1] if src.mode != "RGBA" else src.split()[-1]
                dark = Image.new("RGBA", src.size, (20, 22, 28, 255))
                off = (px - src.width) // 2
                img.paste(dark, (off, off), alpha)
            return img

        return self._photo(("trait", api, style, px), build)

    def logo(self, size: int):
        px = S(size)
        return self._photo(("logo", px), lambda: Image.open(RESOURCES / "logo.png")
                           .convert("RGBA").resize((px, px), Image.LANCZOS))

    def badge(self, text: str, color: str, size: int, fg: str = BG):
        """Pastille arrondie avec une lettre ou un chiffre (tier S/A/B/C, placement)."""
        px = S(size)

        def build():
            scale = 4  # dessin en grand puis réduction, pour des bords lisses
            big = Image.new("RGBA", (px * scale, px * scale), (0, 0, 0, 0))
            d = ImageDraw.Draw(big)
            d.rounded_rectangle([0, 0, px * scale - 1, px * scale - 1], radius=px * scale // 4,
                                fill=color)
            d.text((px * scale / 2, px * scale / 2), text,
                   font=_font(int(px * scale * (0.55 if len(text) < 2 else 0.42))),
                   fill=fg, anchor="mm")
            return big.resize((px, px), Image.LANCZOS)

        return self._photo(("badge", text, color, px, fg), build)


# ======================================================================= widgets

def recolor(widget: tk.Misc, bg: str):
    """Change le fond d'un widget et de tous ses enfants (effet de survol)."""
    try:
        if widget.cget("bg") in (CARD, CARD_HOVER):
            widget.configure(bg=bg)
    except tk.TclError:
        pass
    for child in widget.winfo_children():
        recolor(child, bg)


def bind_tree(widget: tk.Misc, event: str, handler):
    widget.bind(event, handler, add="+")
    for child in widget.winfo_children():
        bind_tree(child, event, handler)


class ScrollFrame(tk.Frame):
    """Zone défilante : ajouter les widgets dans .inner."""

    def __init__(self, parent, bg=BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>",
                         lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda e: self.unbind_all("<MouseWheel>"))

    def _wheel(self, e):
        if self.canvas.yview() != (0.0, 1.0):
            self.canvas.yview_scroll(int(-e.delta / 120) * 2, "units")

    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0)

    def width(self) -> int:
        w = self.canvas.winfo_width()
        return w if w > 50 else S(600)


class Button(tk.Label):
    """Bouton plat avec survol."""

    def __init__(self, parent, text, command, primary=False, small=False, **kw):
        self.bg = GOLD if primary else "#272c38"
        self.hover = "#ffd27a" if primary else "#323846"
        self.fg = "#15171c" if primary else FG
        super().__init__(parent, text=text, bg=self.bg, fg=self.fg, cursor="hand2",
                         font=FONTS["bold"] if not small else FONTS["small"],
                         padx=S(10 if small else 14), pady=S(3 if small else 6), **kw)
        self.command = command
        self.enabled = True
        self.bind("<Button-1>", lambda e: self.enabled and self.command())
        self.bind("<Enter>", lambda e: self.enabled and self.configure(bg=self.hover))
        self.bind("<Leave>", lambda e: self.configure(bg=self.bg if self.enabled else BORDER))

    def set_enabled(self, on: bool):
        self.enabled = on
        self.configure(bg=self.bg if on else BORDER, fg=self.fg if on else MUTED,
                       cursor="hand2" if on else "arrow")


class Entry(tk.Frame):
    """Champ de texte avec bordure et texte d'aide."""

    def __init__(self, parent, variable: tk.StringVar, placeholder="", width=24, show=""):
        super().__init__(parent, bg=BORDER, padx=1, pady=1)
        self.var, self.placeholder, self.show = variable, placeholder, show
        self.entry = tk.Entry(self, textvariable=variable, width=width, bg=CARD, fg=FG,
                              insertbackground=FG, relief="flat", font=FONTS["body"], bd=S(5),
                              show=show)
        self.entry.pack(fill="both", expand=True)
        self.entry.bind("<FocusIn>", self._in)
        self.entry.bind("<FocusOut>", self._out)
        self._ph = False
        self._out()

    def _in(self, _e=None):
        self.configure(bg=GOLD)
        if self._ph:
            self._ph = False
            self.var.set("")
            self.entry.configure(fg=FG, show=self.show)

    def _out(self, _e=None):
        self.configure(bg=BORDER)
        if not self.var.get() and self.placeholder:
            self._ph = True
            self.var.set(self.placeholder)
            self.entry.configure(fg=MUTED, show="")

    def get(self) -> str:
        return "" if self._ph else self.var.get().strip()

    def set_show(self, show: str):
        self.show = show
        if not self._ph:
            self.entry.configure(show=show)


class Tooltip:
    """Petite bulle d'aide qui suit la souris."""

    def __init__(self, root: tk.Misc):
        self.root = root
        self.win = None

    def show(self, text: str, x: int, y: int):
        if self.win is None:
            self.win = tk.Toplevel(self.root)
            self.win.overrideredirect(True)
            self.win.attributes("-topmost", True)
            self.label = tk.Label(self.win, bg=PANEL, fg=FG, font=FONTS["small"], justify="left",
                                  padx=S(8), pady=S(4), highlightthickness=1,
                                  highlightbackground=BORDER)
            self.label.pack()
        self.label.configure(text=text)
        self.win.geometry(f"+{x + S(14)}+{y + S(14)}")
        self.win.deiconify()
        self.win.lift()

    def hide(self):
        if self.win is not None:
            self.win.withdraw()

    def attach(self, widget: tk.Misc, text_fn):
        widget.bind("<Motion>", lambda e: self.show(text_fn(), e.x_root, e.y_root), add="+")
        widget.bind("<Leave>", lambda e: self.hide(), add="+")
