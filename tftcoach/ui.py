"""Interface : fenêtre principale (Compos méta, Coach, Paramètres) et overlay en jeu."""

import queue
import subprocess
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime
from tkinter import ttk

from . import __version__, advice, assets, gamewatch, paths, stats, updater
from . import theme as T
from .riot import RiotClient, RiotError
from .theme import FONTS, S

RIOT_DISCLAIMER = (
    "TFT Coach n'est pas approuvé par Riot Games et ne reflète pas les opinions de Riot Games "
    "ni de quiconque officiellement impliqué dans la production ou la gestion des propriétés "
    "de Riot Games. Riot Games et toutes les propriétés associées sont des marques commerciales "
    "ou déposées de Riot Games, Inc. Noms et icônes : CommunityDragon."
)


def speak(text: str):
    """Lecture vocale avec la synthèse intégrée à Windows (voix française si installée)."""
    script = (
        "[Console]::InputEncoding=[Text.Encoding]::UTF8;"
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$fr=$s.GetInstalledVoices()|?{$_.VoiceInfo.Culture.Name -like 'fr*'}|select -First 1;"
        "if($fr){$s.SelectVoice($fr.VoiceInfo.Name)};"
        "$s.Speak([Console]::In.ReadToEnd())"
    )
    proc = subprocess.Popen(["powershell", "-NoProfile", "-Command", script],
                            stdin=subprocess.PIPE,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    proc.communicate(text.encode("utf-8"))


def label(parent, text="", font="body", fg=T.FG, bg=T.CARD, **kw):
    return tk.Label(parent, text=text, font=FONTS[font], fg=fg, bg=bg, **kw)


def trend_text(comp: dict):
    """(symbole, texte, couleur) de la tendance depuis la mise à jour précédente, ou None."""
    if comp.get("new"):
        return "●", " nouvelle", T.LINK
    t = comp.get("trend")
    if t is None:
        return None
    if t >= 0.05:
        return "▲", f" +{t:.2f}", T.GOOD
    if t <= -0.05:
        return "▼", f" {t:.2f}", T.BAD
    return "=", " stable", T.MUTED


# ==================================================================== carte compo

class CompCard(tk.Frame):
    def __init__(self, parent, app: "App", comp: dict, rank: int, compact: bool,
                 expanded: bool, on_toggle, width: int):
        super().__init__(parent, bg=T.CARD, padx=S(10 if not compact else 8),
                         pady=S(8 if not compact else 6))
        self.app, self.comp, self.compact = app, comp, compact
        icons = app.icons
        u_size = 28 if compact else 40

        # --- en-tête : tier, titre, placement moyen
        head = tk.Frame(self, bg=T.CARD)
        head.pack(fill="x")
        tier = comp.get("tier", stats.tier_letter(comp["avg_place"]))
        label(head, image=icons.badge(tier, T.TIER_COLORS[tier], 26 if compact else 34)).pack(
            side="left", padx=(0, S(8)))
        txt = tk.Frame(head, bg=T.CARD)
        txt.pack(side="left", fill="x", expand=True)
        label(txt, assets.comp_title(comp), "bold" if compact else "title", anchor="w").pack(
            fill="x")
        label(txt, f"Top 4 {comp['top4']:.0f} %  ·  Top 1 {comp['win']:.0f} %  ·  "
                   f"{comp['games']} parties", "tiny" if compact else "small", T.MUTED,
              anchor="w").pack(fill="x")
        right = tk.Frame(head, bg=T.CARD)
        right.pack(side="right")
        label(right, f"{comp['avg_place']:.2f}", "title" if compact else "h1",
              T.comp_color(comp["avg_place"])).pack(anchor="e")
        if not compact:
            label(right, "place moyenne", "tiny", T.MUTED).pack(anchor="e")
        trend = trend_text(comp)
        if trend:
            mark, text, color = trend
            row_t = tk.Frame(right, bg=T.CARD)
            row_t.pack(anchor="e")
            label(row_t, mark, "tiny", color).pack(side="left")  # le symbole porte la couleur,
            label(row_t, text, "tiny", T.MUTED).pack(side="left")  # le texte reste neutre

        # --- champions (carry en premier, avec ses objets)
        row = tk.Frame(self, bg=T.CARD)
        row.pack(fill="x", pady=(S(6), 0))
        carry_id = comp["carry"]["id"]
        units = sorted(comp.get("core", []), key=lambda u: (u["id"] != carry_id,
                                                            -(assets.cost(u["id"]) or 0)))
        max_units = max(1, (width - S(30)) // S(u_size + 6))
        for u in units[:max_units]:
            cell = tk.Frame(row, bg=T.CARD)
            cell.pack(side="left", padx=(0, S(5)), anchor="n")
            label(cell, image=icons.unit(u["id"], u_size, highlight=u["id"] == carry_id)).pack()
            items = comp["carry"]["items"] if u["id"] == carry_id else []
            if items:
                it_row = tk.Frame(cell, bg=T.CARD)
                it_row.pack(pady=(S(2), 0))
                for it in items[:3]:
                    label(it_row, image=icons.item(it, 12 if compact else 13)).pack(side="left")
            if not compact:
                label(cell, assets.name(u["id"])[:9], "tiny", T.MUTED).pack()

        if expanded:
            self._details(width)

        bind_click = lambda e: on_toggle(comp)  # noqa: E731
        T.bind_tree(self, "<Button-1>", bind_click)
        T.bind_tree(self, "<Enter>", lambda e: T.recolor(self, T.CARD_HOVER))
        T.bind_tree(self, "<Leave>", self._leave)
        self.configure(cursor="hand2")

    def _leave(self, e):
        x, y = self.winfo_pointerxy()
        w = self.winfo_containing(x, y)
        while w is not None and w is not self:
            w = w.master
        if w is None:
            T.recolor(self, T.CARD)

    def _section(self, title):
        label(self, title, "bold", T.GOLD, anchor="w").pack(fill="x", pady=(S(8), S(2)))

    def _details(self, width):
        icons, comp, compact = self.app.icons, self.comp, self.compact
        tk.Frame(self, bg=T.BORDER, height=1).pack(fill="x", pady=(S(8), 0))

        if comp.get("traits"):
            self._section("Synergies")
            per_row = 2 if compact else 4
            grid = tk.Frame(self, bg=T.CARD)
            grid.pack(fill="x")
            for i, t in enumerate(comp["traits"]):
                cell = tk.Frame(grid, bg=T.CARD)
                cell.grid(row=i // per_row, column=i % per_row, sticky="w", padx=(0, S(12)),
                          pady=S(1))
                label(cell, image=icons.trait(t["id"], t.get("style", 1), 20)).pack(side="left")
                label(cell, f" {t['num']} {assets.name(t['id'])}", "small").pack(side="left")

        others = [u for u in comp.get("core", []) if u["items"] and u["id"] != comp["carry"]["id"]]
        self._section("Objets du carry" if not others else "Objets")
        for u in [{"id": comp["carry"]["id"], "items": comp["carry"]["items"]}] + others:
            r = tk.Frame(self, bg=T.CARD)
            r.pack(fill="x", pady=S(1))
            label(r, image=icons.unit(u["id"], 22)).pack(side="left")
            label(r, f"  {assets.name(u['id'])} :  ", "small").pack(side="left")
            for it in u["items"]:
                label(r, image=icons.item(it, 20)).pack(side="left", padx=(0, S(2)))
                if not compact:
                    label(r, assets.name(it) + "   ", "small", T.MUTED).pack(side="left")

        if comp.get("augments"):
            self._section("Meilleurs augments")
            for a in comp["augments"][:5 if not compact else 3]:
                r = tk.Frame(self, bg=T.CARD)
                r.pack(fill="x", pady=S(1))
                label(r, image=icons.item(a["id"], 22)).pack(side="left")
                label(r, f"  {assets.name(a['id'])}", "small", anchor="w").pack(side="left")
                label(r, f"{a['avg_place']:.2f}  ({a['games']})", "small",
                      T.comp_color(a["avg_place"])).pack(side="right")

        if comp.get("avg_level"):
            label(self, f"Niveau final moyen : {comp['avg_level']}", "small", T.MUTED,
                  anchor="w").pack(fill="x", pady=(S(8), 0))


class CompList(tk.Frame):
    """Recherche + liste défilante de compos."""

    def __init__(self, parent, app: "App", compact: bool):
        super().__init__(parent, bg=T.BG)
        self.app, self.compact = app, compact
        self.expanded: set[tuple] = set()
        self.query = tk.StringVar()
        self.search = T.Entry(self, self.query, "Rechercher un champion, une synergie…")
        self.search.pack(fill="x", pady=(0, S(6)))
        self._job = None
        self.query.trace_add("write", lambda *_: self._debounce())
        self.scroll = T.ScrollFrame(self)
        self.scroll.pack(fill="both", expand=True)
        self.scroll.canvas.bind("<Configure>", lambda e: self._resized(e.width), add="+")
        self._last_w = 0

    def _resized(self, w):
        if abs(w - self._last_w) > S(40):
            self._last_w = w
            self._debounce()

    def _debounce(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(150, self.render)

    def _visible(self, comp) -> bool:
        q = self.search.get().lower().split()
        if not q:
            return True
        hay = " ".join([assets.comp_title(comp), comp.get("name", ""),
                        *(assets.name(t["id"]) for t in comp.get("traits", [])),
                        *(assets.name(u["id"]) for u in comp.get("core", []))]).lower()
        return all(w in hay for w in q)

    def toggle(self, comp):
        self.expanded ^= {tuple(comp["key"])}
        y = self.scroll.canvas.yview()[0]
        self.render(keep_scroll=True)
        self.scroll.canvas.update_idletasks()
        self.scroll.canvas.yview_moveto(y)

    def render(self, keep_scroll=False):
        self._job = None
        inner = self.scroll.inner
        for w in inner.winfo_children():
            w.destroy()
        if not keep_scroll:
            self.scroll.canvas.yview_moveto(0)
        meta = self.app.meta
        if not meta:
            box = tk.Frame(inner, bg=T.BG)
            box.pack(pady=S(40))
            label(box, image=self.app.icons.logo(64), bg=T.BG).pack()
            label(box, "Pas encore de stats", "title", bg=T.BG).pack(pady=(S(10), S(4)))
            label(box, "Va dans Paramètres, colle ta clé API Riot\npuis clique sur "
                       "« Mettre à jour les stats ».", "small", T.MUTED, bg=T.BG,
                  justify="center").pack()
            return
        comps = [c for c in meta.get("comps", []) if self._visible(c)]
        if not comps:
            label(inner, "Aucune compo ne correspond.", "small", T.MUTED, bg=T.BG).pack(
                pady=S(20))
        width = self.scroll.width()
        for rank, c in enumerate(comps, 1):
            CompCard(inner, self.app, c, rank, self.compact, tuple(c["key"]) in self.expanded,
                     self.toggle, width).pack(fill="x", pady=(0, S(6)), padx=(0, S(4)))


# ======================================================================== overlay

class OverlayWindow(tk.Toplevel):
    """Fenêtre sans bordure, toujours au premier plan, déplaçable et redimensionnable."""

    def __init__(self, app: "App"):
        super().__init__(app)
        self.app = app
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=T.BORDER, padx=1, pady=1)
        self.geometry(app.settings.get("overlay_geometry") or f"{S(340)}x{S(600)}+40+120")
        self.collapsed = False

        body = tk.Frame(self, bg=T.BG)
        body.pack(fill="both", expand=True)
        bar = tk.Frame(body, bg=T.PANEL, padx=S(8), pady=S(6))
        bar.pack(fill="x")
        logo = label(bar, image=app.icons.logo(18), bg=T.PANEL)
        logo.pack(side="left")
        title = label(bar, "  TFT Coach", "bold", T.GOLD, bg=T.PANEL)
        title.pack(side="left")
        for txt, cmd in (("✕", self.close), ("—", self.toggle)):
            b = label(bar, txt, "bold", T.MUTED, bg=T.PANEL, cursor="hand2", padx=S(6))
            b.pack(side="right")
            b.bind("<Button-1>", lambda e, c=cmd: c())
            b.bind("<Enter>", lambda e, w=b: w.config(fg=T.FG))
            b.bind("<Leave>", lambda e, w=b: w.config(fg=T.MUTED))
        for w in (bar, logo, title):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)

        self.content = tk.Frame(body, bg=T.BG, padx=S(6), pady=S(6))
        self.content.pack(fill="both", expand=True)
        tabs = tk.Frame(self.content, bg=T.BG)
        tabs.pack(fill="x", pady=(0, S(6)))
        self.tab_btns = {}
        for key, text in (("comps", "Compos"), ("items", "Objets")):
            b = label(tabs, text, "bold", T.MUTED, bg=T.BG, padx=S(10), pady=S(2),
                      cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", lambda e, k=key: self.show(k))
            self.tab_btns[key] = b
        label(tabs, "Ctrl+Maj+T : afficher/cacher", "tiny", T.MUTED, bg=T.BG).pack(side="right")
        self.list = CompList(self.content, app, compact=True)
        self.items = RecipeGrid(self.content, app, cell=24)
        self.show("comps")
        grip = label(self.content, "◢", "tiny", T.MUTED, bg=T.BG, cursor="size_nw_se")
        grip.place(relx=1, rely=1, anchor="se")
        grip.bind("<ButtonPress-1>", self._resize_start)
        grip.bind("<B1-Motion>", self._resize_move)
        self.after(50, self.list.render)

    def show(self, key):
        self.current = key
        for k, b in self.tab_btns.items():
            b.config(fg=T.GOLD if k == key else T.MUTED, bg=T.CARD if k == key else T.BG)
        self.list.pack_forget()
        self.items.pack_forget()
        (self.list if key == "comps" else self.items).pack(fill="both", expand=True)

    def toggle_visible(self):
        if self.state() == "withdrawn":
            self.deiconify()
            self.attributes("-topmost", True)
            self.lift()
        else:
            self.withdraw()

    def _drag_start(self, e):
        self._dx, self._dy = e.x_root - self.winfo_x(), e.y_root - self.winfo_y()

    def _drag_move(self, e):
        self.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def _resize_start(self, e):
        self._rw, self._rh = self.winfo_width(), self.winfo_height()
        self._rx, self._ry = e.x_root, e.y_root

    def _resize_move(self, e):
        w = max(S(280), self._rw + e.x_root - self._rx)
        h = max(S(200), self._rh + e.y_root - self._ry)
        self.geometry(f"{w}x{h}")

    def toggle(self):
        self.collapsed = not self.collapsed
        if self.collapsed:
            self._h = self.winfo_height()
            self.content.pack_forget()
            self.geometry(f"{self.winfo_width()}x{S(34)}")
        else:
            self.content.pack(fill="both", expand=True)
            self.geometry(f"{self.winfo_width()}x{getattr(self, '_h', S(600))}")

    def close(self):
        if not self.collapsed:
            self.app.settings["overlay_geometry"] = self.geometry()
            paths.save_settings(self.app.settings)
        self.app.overlay = None
        self.destroy()


# ================================================================ recettes d'objets

class RecipeGrid(tk.Frame):
    """Tableau composant × composant -> objet. Survole une case pour voir le nom."""

    def __init__(self, parent, app: "App", cell: int = 30, title: bool = False):
        super().__init__(parent, bg=T.BG)
        self.app, self.cell, self.title = app, cell, title
        self.tip = T.Tooltip(self)
        self.render()

    def render(self):
        for w in self.winfo_children():
            w.destroy()
        comps, table = assets.recipes()
        if not table:
            label(self, "Recettes indisponibles : lance « Mettre à jour les stats ».", "small",
                  T.MUTED, bg=T.BG).pack(pady=S(20))
            return
        if self.title:
            label(self, "Recettes d'objets", "h1", bg=T.BG, anchor="w").pack(fill="x")
            label(self, "Ligne + colonne = objet. Survole une case pour voir son nom.", "small",
                  T.MUTED, bg=T.BG, anchor="w").pack(fill="x", pady=(0, S(10)))
        grid = tk.Frame(self, bg=T.BG)
        grid.pack(anchor="w")
        icons, pad = self.app.icons, S(1)

        def cell(r, c, api, header=False):
            w = label(grid, image=icons.item(api, self.cell),
                      bg=T.PANEL if header else T.CARD, padx=pad, pady=pad)
            w.grid(row=r, column=c, padx=S(1), pady=S(1))
            self.tip.attach(w, lambda a=api: assets.name(a))

        for i, comp in enumerate(comps, 1):
            cell(0, i, comp, header=True)
            cell(i, 0, comp, header=True)
        for i, a in enumerate(comps, 1):
            for j, b in enumerate(comps, 1):
                item = table.get(tuple(sorted((a, b))))
                if item:
                    cell(i, j, item)
                else:
                    tk.Frame(grid, bg=T.BG, width=S(self.cell) + 2 * pad,
                             height=S(self.cell) + 2 * pad).grid(row=i, column=j)


class ItemsTab(tk.Frame):
    def __init__(self, parent, app: "App"):
        super().__init__(parent, bg=T.BG, padx=S(16), pady=S(12))
        self.grid_view = RecipeGrid(self, app, cell=40, title=True)
        self.grid_view.pack(fill="both", expand=True, anchor="w")

    def refresh(self):
        self.grid_view.render()


# ================================================================== progression

class ProgressChart(tk.Canvas):
    """Tes placements, partie par partie (la plus ancienne à gauche).
    Barres ancrées en bas : plus la barre est haute, meilleure est la place.
    La ligne pointillée sépare top 4 et bas de tableau."""

    def __init__(self, parent, games: list[dict], width: int, height: int = 150):
        super().__init__(parent, bg=T.CARD, highlightthickness=0, width=width,
                         height=S(height))
        self.games = list(reversed(games))  # l'API renvoie la plus récente en premier
        self.tip = T.Tooltip(self)
        self.bars = []
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: self.tip.hide())

    def draw(self):
        self.delete("all")
        self.bars = []
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50 or not self.games:
            return
        left, right, top, bottom = S(34), S(8), S(10), S(22)
        plot_w, plot_h = w - left - right, h - top - bottom

        def y_of(place):  # 1re place en haut, 8e en bas (hauteur de barre = 9 - place)
            return top + plot_h * (place - 1) / 8

        base = top + plot_h
        for place in (1, 4, 8):  # graduations discrètes
            y = y_of(place) if place != 8 else y_of(8)
            self.create_text(left - S(8), y, text=f"{place}e" if place > 1 else "1re",
                             fill=T.MUTED, font=FONTS["tiny"], anchor="e")
        y4 = (y_of(4) + y_of(5)) / 2
        self.create_line(left, y4, w - right, y4, fill=T.BORDER, dash=(4, 3), width=1)
        self.create_text(w - right, y4 - S(7), text="top 4", fill=T.MUTED, font=FONTS["tiny"],
                         anchor="e")
        self.create_line(left, base, w - right, base, fill=T.BORDER)

        n = len(self.games)
        slot = plot_w / n
        bar_w = max(S(4), min(S(26), slot - S(2)))  # 2 px d'écart entre les barres
        for i, g in enumerate(self.games):
            p = g["placement"]
            x0 = left + i * slot + (slot - bar_w) / 2
            y0 = y_of(p) if p > 1 else top
            color = T.GOLD if p == 1 else T.GOOD if p <= 4 else T.BAD
            r = min(S(4), bar_w / 2)  # extrémité arrondie de 4 px, base carrée
            self.create_rectangle(x0, y0 + r, x0 + bar_w, base, fill=color, outline="")
            self.create_oval(x0, y0, x0 + bar_w, y0 + 2 * r, fill=color, outline="")
            self.bars.append((left + i * slot, left + (i + 1) * slot, g))
        self.create_text(left, h - S(6), text="plus ancienne", fill=T.MUTED, font=FONTS["tiny"],
                         anchor="w")
        self.create_text(w - right, h - S(6), text="plus récente", fill=T.MUTED,
                         font=FONTS["tiny"], anchor="e")

    def _hover(self, e):
        for x0, x1, g in self.bars:
            if x0 <= e.x < x1:  # toute la colonne est cliquable, pas seulement la barre
                when = ""
                if g.get("datetime"):
                    when = datetime.fromtimestamp(g["datetime"] / 1000).strftime("%d/%m %Hh%M") + "\n"
                p = g["placement"]
                self.tip.show(f"{when}{p}{'re' if p == 1 else 'e'} place\n{g['comp']}",
                              e.x_root, e.y_root)
                return
        self.tip.hide()


# ========================================================================= onglets

class MetaTab(tk.Frame):
    def __init__(self, parent, app: "App"):
        super().__init__(parent, bg=T.BG, padx=S(16), pady=S(12))
        top = tk.Frame(self, bg=T.BG)
        top.pack(fill="x", pady=(0, S(8)))
        col = tk.Frame(top, bg=T.BG)
        col.pack(side="left", fill="x", expand=True)
        label(col, "Meilleures compos du patch", "h1", bg=T.BG, anchor="w").pack(fill="x")
        self.info = label(col, "", "small", T.MUTED, bg=T.BG, anchor="w")
        self.info.pack(fill="x")
        T.Button(top, "Ouvrir l'overlay en jeu", app.open_overlay, primary=True).pack(
            side="right")
        self.list = CompList(self, app, compact=False)
        self.list.pack(fill="both", expand=True)
        label(self, "Astuce : mets TFT en « Fenêtré sans bordure » pour garder l'overlay "
                    "au-dessus du jeu.", "tiny", T.MUTED, bg=T.BG, anchor="w").pack(
            fill="x", pady=(S(6), 0))

    def refresh(self, meta):
        if meta:
            lad = meta.get("ladder") or {}
            who = (f"des {lad['players']} meilleurs joueurs (jusqu'à {lad['lowest']})"
                   if lad.get("lowest") else "de haut niveau")
            self.info.config(text=f"Set {meta.get('set')}  ·  {len(meta.get('comps', []))} compos  ·  "
                                  f"{meta.get('matches')} parties {who}  ·  "
                                  f"mis à jour le {meta.get('generated_at')}")
        else:
            self.info.config(text="Aucune stat pour l'instant.")
        self.list.render()


class CoachTab(tk.Frame):
    def __init__(self, parent, app: "App"):
        super().__init__(parent, bg=T.BG, padx=S(16), pady=S(12))
        self.app = app
        self.summary_text = ""
        self.last = None

        label(self, "Coach après-partie", "h1", bg=T.BG, anchor="w").pack(fill="x")
        label(self, "Analyse tes dernières parties classées et compare-les aux stats méta.",
              "small", T.MUTED, bg=T.BG, anchor="w").pack(fill="x", pady=(0, S(10)))

        form = tk.Frame(self, bg=T.BG)
        form.pack(fill="x")
        self.riot_id = tk.StringVar(value=app.settings["riot_id"])
        self.id_entry = T.Entry(form, self.riot_id, "Riot ID, ex. Pseudo#EUW", width=26)
        self.id_entry.pack(side="left")
        self.id_entry.entry.bind("<Return>", lambda e: self.run())
        label(form, "Parties", "small", T.MUTED, bg=T.BG).pack(side="left", padx=(S(12), S(4)))
        self.count = tk.IntVar(value=app.settings["coach_games"])
        tk.Spinbox(form, from_=1, to=30, textvariable=self.count, width=3, bg=T.CARD, fg=T.FG,
                   relief="flat", buttonbackground=T.CARD, font=FONTS["body"],
                   insertbackground=T.FG).pack(side="left", ipady=S(3))
        self.btn = T.Button(form, "Analyser", self.run, primary=True)
        self.btn.pack(side="right")
        self.voice_btn = T.Button(form, "🔊  Écouter", self.read_aloud)
        self.voice_btn.pack(side="right", padx=S(8))
        self.voice_btn.set_enabled(False)

        self.status = label(self, "", "small", T.MUTED, bg=T.BG, anchor="w")
        self.status.pack(fill="x", pady=(S(6), S(6)))
        self.scroll = T.ScrollFrame(self)
        self.scroll.pack(fill="both", expand=True)

    def run(self):
        if not self.app.meta:
            self.status.config(text="Il faut d'abord des stats méta : Paramètres → "
                                    "« Mettre à jour les stats ».", fg=T.BAD)
            return
        s = self.app.settings
        s["riot_id"] = self.id_entry.get()
        s["coach_games"] = int(self.count.get())
        paths.save_settings(s)
        _platform, region = paths.SERVERS[s["server"]]
        count = s["coach_games"]
        self.btn.set_enabled(False)
        self.voice_btn.set_enabled(False)
        self.status.config(fg=T.MUTED)

        def job(log):
            client = RiotClient(s["api_key"], log=log)
            log("Recherche du compte…")
            puuid = self.app.puuid(client, region)
            matches = []
            for mid in client.match_ids(region, puuid, count * 2):
                log(f"Téléchargement de tes parties… {len(matches)}/{count}")
                m = client.match(region, mid, paths.MY_CACHE)
                if m.get("info", {}).get("queue_id") == stats.RANKED_QUEUE_ID:
                    matches.append(m)
                if len(matches) >= count:
                    break
            log("Chargement des icônes…")
            try:
                if not assets.has_index():
                    assets.update_index()
                ids = set()
                for m in matches:
                    for p in m["info"]["participants"]:
                        if p.get("puuid") == puuid:
                            ids.update(p.get("augments", []) or [])
                            for u in p.get("units", []):
                                ids.add(u["character_id"])
                                ids.update(u.get("itemNames", []))
                assets.download_icons(ids)
            except Exception:
                pass  # icônes de secours
            return puuid, matches

        def error(msg):
            self.status.config(text=f"Erreur : {msg}", fg=T.BAD)
            self.btn.set_enabled(True)

        self.app.run_job(job, on_log=lambda m, *_: self.status.config(text=m),
                         on_done=lambda r: self.show(*r), on_error=error)

    def show(self, puuid, matches):
        self.last = (puuid, matches)
        self.app.icons.clear()
        meta = self.app.meta
        games = [g for g in (advice.analyse_game(m, puuid, meta) for m in matches) if g]
        s = advice.summarize(games)
        self.summary_text = advice.spoken_summary(s)
        self.scroll.clear()
        inner, width = self.scroll.inner, self.scroll.width()
        wrap = width - S(70)

        # --- résumé
        card = tk.Frame(inner, bg=T.CARD, padx=S(14), pady=S(12))
        card.pack(fill="x", pady=(0, S(8)), padx=(0, S(4)))
        if not games:
            label(card, "Aucune partie classée trouvée.", "body").pack(anchor="w")
        else:
            nums = tk.Frame(card, bg=T.CARD)
            nums.pack(fill="x")
            for value, caption, color in (
                    (f"{s['avg_place']:.2f}", "place moyenne", T.comp_color(s["avg_place"])),
                    (f"{s['top4']} %", "top 4", T.FG),
                    (str(s["wins"]), "victoire(s)", T.GOLD),
                    (str(s["games"]), "parties", T.FG)):
                cell = tk.Frame(nums, bg=T.CARD)
                cell.pack(side="left", padx=(0, S(28)))
                label(cell, value, "big", color).pack(anchor="w")
                label(cell, caption, "small", T.MUTED).pack(anchor="w")
            label(card, self.summary_text, "body", wraplength=wrap, justify="left",
                  anchor="w").pack(fill="x", pady=(S(10), S(4)))
            label(card, "Compos les plus jouées : " +
                  ", ".join(f"{c} ({k})" for c, k in s["comps"]), "small", T.MUTED,
                  wraplength=wrap, justify="left", anchor="w").pack(fill="x")
            if any(g["set"] != meta.get("set") for g in games):
                label(card, "Certaines parties viennent d'un autre set que les stats méta : "
                            "leurs conseils sont moins fiables.", "small", T.MID,
                      wraplength=wrap, justify="left", anchor="w").pack(fill="x", pady=(S(4), 0))

        # --- progression et tes compos
        if len(games) >= 2:
            card = tk.Frame(inner, bg=T.CARD, padx=S(14), pady=S(12))
            card.pack(fill="x", pady=(0, S(8)), padx=(0, S(4)))
            label(card, "Ta progression", "title", T.GOLD, anchor="w").pack(fill="x")
            label(card, "Une barre par partie : plus elle est haute, meilleure est ta place.",
                  "small", T.MUTED, anchor="w").pack(fill="x", pady=(0, S(6)))
            ProgressChart(card, games, width - S(60)).pack(fill="x")

            card = tk.Frame(inner, bg=T.CARD, padx=S(14), pady=S(12))
            card.pack(fill="x", pady=(0, S(8)), padx=(0, S(4)))
            label(card, "Tes compos", "title", T.GOLD, anchor="w").pack(fill="x", pady=(0, S(6)))
            table = tk.Frame(card, bg=T.CARD)
            table.pack(fill="x")
            for col, (text, anchor) in enumerate((("Compo", "w"), ("Parties", "e"),
                                                  ("Place moy.", "e"), ("Top 4", "e"))):
                label(table, text, "small", T.MUTED, anchor=anchor).grid(
                    row=0, column=col, sticky="ew", padx=(0, S(16)), pady=(0, S(4)))
            table.columnconfigure(0, weight=1)
            for r, row in enumerate(advice.comp_breakdown(games)[:8], 1):
                label(table, row["comp"], "body", anchor="w").grid(row=r, column=0, sticky="ew",
                                                                   padx=(0, S(16)))
                label(table, str(row["games"]), "body", anchor="e").grid(row=r, column=1,
                                                                         sticky="ew", padx=(0, S(16)))
                label(table, f"{row['avg_place']:.2f}", "bold",
                      T.comp_color(row["avg_place"]), anchor="e").grid(row=r, column=2,
                                                                     sticky="ew", padx=(0, S(16)))
                label(table, f"{row['top4']} %", "body", anchor="e").grid(row=r, column=3,
                                                                          sticky="ew", padx=(0, S(16)))

        # --- parties
        for g in games:
            self._game_card(inner, g, wrap)

        self.status.config(text=f"{len(games)} partie(s) analysée(s).", fg=T.MUTED)
        self.btn.set_enabled(True)
        self.voice_btn.set_enabled(bool(games))

    def _game_card(self, inner, g, wrap):
        icons = self.app.icons
        card = tk.Frame(inner, bg=T.CARD, padx=S(12), pady=S(10))
        card.pack(fill="x", pady=(0, S(6)), padx=(0, S(4)))
        head = tk.Frame(card, bg=T.CARD)
        head.pack(fill="x")
        p = g["placement"]
        label(head, image=icons.badge(str(p), T.place_color(p), 34)).pack(side="left",
                                                                         padx=(0, S(10)))
        col = tk.Frame(head, bg=T.CARD)
        col.pack(side="left", fill="x", expand=True)
        label(col, g["comp"], "title", anchor="w").pack(fill="x")
        label(col, f"{p}{'re' if p == 1 else 'e'} place  ·  niveau {g['level']}", "small",
              T.MUTED, anchor="w").pack(fill="x")

        board = tk.Frame(card, bg=T.CARD)
        board.pack(fill="x", pady=(S(8), 0))
        units = sorted(g["board"], key=lambda u: (-len(u["items"]), -(assets.cost(u["id"]) or 0)))
        for u in units[:max(1, (self.scroll.width() - S(40)) // S(46))]:
            cell = tk.Frame(board, bg=T.CARD)
            cell.pack(side="left", padx=(0, S(4)), anchor="n")
            label(cell, "★" * u.get("tier", 1), "tiny",
                  T.GOLD if u.get("tier", 1) >= 2 else T.MUTED).pack()
            label(cell, image=icons.unit(u["id"], 38)).pack()
            if u["items"]:
                it = tk.Frame(cell, bg=T.CARD)
                it.pack(pady=(S(2), 0))
                for i in u["items"][:3]:
                    label(it, image=icons.item(i, 12)).pack(side="left")
            label(cell, assets.name(u["id"])[:8], "tiny", T.MUTED).pack()

        if g["augments"]:
            aug = tk.Frame(card, bg=T.CARD)
            aug.pack(fill="x", pady=(S(8), 0))
            for a in g["augments"]:
                label(aug, image=icons.item(a, 18)).pack(side="left")
                label(aug, f" {assets.name(a)}    ", "small", T.MUTED).pack(side="left")

        tips = g["tips"] or ([("ok", "Rien à redire, bien joué.")] if p <= 4 else [(
            "ok", "Pas d'erreur évidente sur le plateau final : regarde plutôt ton économie "
                  "et tes PV en milieu de partie.")])
        box = tk.Frame(card, bg=T.CARD)
        box.pack(fill="x", pady=(S(8), 0))
        for cat, tip in tips:
            r = tk.Frame(box, bg=T.CARD)
            r.pack(fill="x", pady=S(1))
            label(r, "✓" if cat == "ok" else "•", "bold",
                  T.GOOD if cat == "ok" else T.GOLD).pack(side="left", anchor="n")
            label(r, tip, "body", wraplength=wrap - S(20), justify="left", anchor="w").pack(
                side="left", fill="x", padx=(S(6), 0))

    def rerender(self):
        if self.last:
            self.show(*self.last)

    def read_aloud(self):
        if self.summary_text:
            threading.Thread(target=speak, args=(self.summary_text,), daemon=True).start()


class SettingsTab(tk.Frame):
    def __init__(self, parent, app: "App"):
        super().__init__(parent, bg=T.BG)
        self.app = app
        s = app.settings
        scroll = T.ScrollFrame(self)
        scroll.pack(fill="both", expand=True, padx=S(16), pady=S(12))
        root = scroll.inner

        label(root, "Paramètres", "h1", bg=T.BG, anchor="w").pack(fill="x", pady=(0, S(10)))

        # --- clé API
        c = self._card(root, "Clé API Riot")
        row = tk.Frame(c, bg=T.CARD)
        row.pack(fill="x")
        self.key = tk.StringVar(value=s["api_key"])
        self.key_entry = T.Entry(row, self.key, "RGAPI-…", width=46, show="•")
        self.key_entry.pack(side="left")
        self.shown = False
        self.eye = T.Button(row, "Afficher", self._toggle_key, small=True)
        self.eye.pack(side="left", padx=S(8))
        link = label(c, "Obtenir une clé gratuite sur developer.riotgames.com  ↗", "small",
                     T.LINK, cursor="hand2", anchor="w")
        link.pack(fill="x", pady=(S(6), 0))
        link.bind("<Button-1>", lambda e: webbrowser.open("https://developer.riotgames.com"))
        label(c, "La clé de développement expire toutes les 24 h : recolle-la ici avant chaque "
                 "mise à jour.", "small", T.MUTED, anchor="w").pack(fill="x")

        # --- serveur et compte
        c = self._card(root, "Serveur")
        self.server = tk.StringVar(value=s["server"])
        ttk.Combobox(c, textvariable=self.server, values=list(paths.SERVERS), width=8,
                     state="readonly", font=FONTS["body"]).pack(anchor="w")

        # --- stats
        c = self._card(root, "Stats méta")
        row = tk.Frame(c, bg=T.CARD)
        row.pack(fill="x")
        self.players = tk.IntVar(value=s["players"])
        self.matches = tk.IntVar(value=s["matches"])
        for text, var, lo, hi, step in (("Meilleurs joueurs", self.players, 10, 500, 10),
                                        ("Parties max", self.matches, 50, 2000, 50)):
            label(row, text, "body").pack(side="left")
            tk.Spinbox(row, from_=lo, to=hi, increment=step, textvariable=var, width=5,
                       bg=T.BG, fg=T.FG, relief="flat", buttonbackground=T.CARD,
                       font=FONTS["body"], insertbackground=T.FG).pack(
                side="left", padx=(S(6), S(20)), ipady=S(2))
        label(c, "En partant du haut du classement (Challenger, puis Grand Maître, Maître, "
                 "Diamant… si besoin). Environ 10 minutes pour 400 parties (limite de l'API) ; "
                 "les parties déjà téléchargées sont gardées.", "small", T.MUTED, anchor="w",
              justify="left", wraplength=S(620)).pack(
            fill="x", pady=(S(6), 0))
        btns = tk.Frame(c, bg=T.CARD)
        btns.pack(fill="x", pady=(S(10), 0))
        self.update_btn = T.Button(btns, "Mettre à jour les stats", self.update_meta,
                                   primary=True)
        self.update_btn.pack(side="left")
        T.Button(btns, "Enregistrer", self.save).pack(side="left", padx=S(8))
        self.bar = ttk.Progressbar(c, maximum=1.0, style="Gold.Horizontal.TProgressbar")
        self.bar.pack(fill="x", pady=(S(10), S(4)))
        self.status = label(c, "", "small", T.MUTED, anchor="w", justify="left")
        self.status.pack(fill="x")

        # --- en jeu
        c = self._card(root, "En jeu")
        self.opt_vars = {}
        for key, text in (
                ("overlay_auto", "Ouvrir l'overlay automatiquement pendant les parties de TFT"),
                ("hotkey", "Raccourci Ctrl+Maj+T pour afficher ou cacher l'overlay"),
                ("voice_after_game", "Coach vocal automatique à la fin de chaque partie "
                                     "(il faut ton Riot ID dans l'onglet Coach)")):
            var = tk.BooleanVar(value=s.get(key, True))
            self.opt_vars[key] = var
            tk.Checkbutton(c, text=text, variable=var, command=lambda k=key: self._set_opt(k),
                           bg=T.CARD, fg=T.FG, selectcolor=T.BG, activebackground=T.CARD,
                           activeforeground=T.FG, font=FONTS["body"], anchor="w").pack(fill="x")
        label(c, "TFT doit être en mode « Fenêtré sans bordure » pour voir l'overlay par-dessus "
                 "le jeu.", "small", T.MUTED, anchor="w").pack(fill="x", pady=(S(6), 0))
        self.ingame_status = label(c, "", "small", T.MUTED, anchor="w")
        self.ingame_status.pack(fill="x")

        # --- à propos
        c = self._card(root, "À propos")
        head = tk.Frame(c, bg=T.CARD)
        head.pack(fill="x")
        label(head, image=app.icons.logo(36)).pack(side="left")
        label(head, f"  TFT Coach  v{__version__}", "title").pack(side="left")
        upd = tk.Frame(c, bg=T.CARD)
        upd.pack(fill="x", pady=(S(10), 0))
        self.check_btn = T.Button(upd, "Rechercher des mises à jour",
                                  lambda: app.check_updates(manual=True), small=True)
        self.check_btn.pack(side="left")
        self.auto_check = tk.BooleanVar(value=s.get("auto_update", True))
        tk.Checkbutton(upd, text="Vérifier au démarrage", variable=self.auto_check,
                       command=self._save_auto, bg=T.CARD, fg=T.FG, selectcolor=T.BG,
                       activebackground=T.CARD, activeforeground=T.FG,
                       font=FONTS["small"]).pack(side="left", padx=S(12))
        self.update_status = label(c, "", "small", T.MUTED, anchor="w")
        self.update_status.pack(fill="x", pady=(S(4), 0))
        label(c, f"Données : {paths.APP_DIR}", "small", T.MUTED, anchor="w").pack(
            fill="x", pady=(S(6), 0))
        self.disclaimer = label(c, RIOT_DISCLAIMER, "tiny", T.MUTED, anchor="w",
                                justify="left", wraplength=S(560))
        self.disclaimer.pack(fill="x", pady=(S(6), 0))

    def _card(self, parent, title):
        outer = tk.Frame(parent, bg=T.CARD, padx=S(14), pady=S(12))
        outer.pack(fill="x", pady=(0, S(10)), padx=(0, S(4)))
        label(outer, title, "title", T.GOLD, anchor="w").pack(fill="x", pady=(0, S(8)))
        return outer

    def _set_opt(self, key):
        self.app.settings[key] = self.opt_vars[key].get()
        paths.save_settings(self.app.settings)
        if key == "hotkey":
            self.app.set_hotkey(self.opt_vars[key].get())
            if not self.opt_vars[key].get():
                self.ingame_status.config(text="Raccourci désactivé.", fg=T.MUTED)

    def _save_auto(self):
        self.app.settings["auto_update"] = self.auto_check.get()
        paths.save_settings(self.app.settings)

    def _toggle_key(self):
        self.shown = not self.shown
        self.key_entry.set_show("" if self.shown else "•")
        self.eye.configure(text="Masquer" if self.shown else "Afficher")

    def save(self, quiet=False):
        s = self.app.settings
        s["api_key"] = self.key_entry.get()
        s["server"] = self.server.get()
        s["players"] = int(self.players.get())
        s["matches"] = int(self.matches.get())
        paths.save_settings(s)
        if not quiet:
            self.status.config(text="Réglages enregistrés.", fg=T.GOOD)

    def update_meta(self):
        self.save(quiet=True)
        s = self.app.settings
        platform, region = paths.SERVERS[s["server"]]
        self.update_btn.set_enabled(False)
        self.bar["value"] = 0
        self.status.config(fg=T.MUTED)

        def job(log):
            client = RiotClient(s["api_key"], log=log)
            return stats.update_meta(client, platform, region, s["players"], s["matches"],
                                     progress=lambda msg, frac: log(msg, frac))

        def done(meta):
            self.update_btn.set_enabled(True)
            self.status.config(text=f"{len(meta['comps'])} compos calculées sur "
                                    f"{meta['matches']} parties.", fg=T.GOOD)
            self.app.set_meta(meta)

        def error(msg):
            self.update_btn.set_enabled(True)
            self.status.config(text=f"Erreur : {msg}", fg=T.BAD)

        self.app.run_job(job, on_log=self._log, on_done=done, on_error=error)

    def _log(self, msg, frac=None):
        self.status.config(text=msg)
        if frac is not None:
            self.bar["value"] = frac


# ======================================================================== bandeau

class UpdateBanner(tk.Frame):
    """Bandeau sous l'en-tête : « Nouvelle version disponible »."""

    def __init__(self, app: "App"):
        super().__init__(app, bg="#2a2414", padx=S(16), pady=S(8))
        self.app = app
        self.info = None
        self.text = label(self, "", "body", T.FG, bg="#2a2414", anchor="w")
        self.text.pack(side="left", fill="x", expand=True)
        self.later = T.Button(self, "Plus tard", self.hide, small=True)
        self.later.pack(side="right")
        self.go = T.Button(self, "Mettre à jour", lambda: app.install_update(self.info),
                           primary=True, small=True)
        self.go.pack(side="right", padx=S(8))

    def offer(self, info):
        self.info = info
        action = "Mettre à jour" if updater.can_self_update() else "Télécharger"
        self.go.configure(text=action)
        self.go.set_enabled(True)
        self.later.set_enabled(True)
        self.text.config(text=f"✨  TFT Coach {info['version']} est disponible "
                              f"(tu as la {__version__}).", fg=T.FG)
        if not self.winfo_ismapped():
            self.pack(fill="x", after=self.app.header_line)

    def downloading(self):
        self.go.set_enabled(False)
        self.later.set_enabled(False)
        self.text.config(text="Téléchargement de la mise à jour… 0 %")

    def progress(self, frac):
        self.text.config(text=f"Téléchargement de la mise à jour… {frac:.0%}")
        if frac >= 1:
            self.text.config(text="Installation… l'application va redémarrer.")

    def failed(self, msg):
        self.text.config(text=f"Mise à jour impossible : {msg}", fg=T.BAD)
        self.go.configure(text="Ouvrir GitHub")
        self.go.command = lambda: webbrowser.open(self.info["page"])
        self.go.set_enabled(True)
        self.later.set_enabled(True)

    def hide(self):
        self.pack_forget()


# ========================================================================== appli

class App(tk.Tk):
    TABS = (("meta", "Compos méta"), ("items", "Objets"), ("coach", "Coach"),
            ("settings", "Paramètres"))

    def __init__(self):
        T.enable_dpi_awareness()
        super().__init__()
        T.init(self)
        T.set_window_icon(self)
        self.title("TFT Coach")
        self.configure(bg=T.BG)
        self.geometry(f"{S(780)}x{S(760)}")
        self.minsize(S(600), S(500))
        self.icons = T.Icons()
        self.settings = paths.load_settings()
        self.meta = stats.load_meta()
        self.overlay: OverlayWindow | None = None
        self._q: queue.Queue = queue.Queue()

        self._build_header()
        self.banner = UpdateBanner(self)
        self.body = tk.Frame(self, bg=T.BG)
        self.body.pack(fill="both", expand=True)
        self.tabs = {"meta": MetaTab(self.body, self), "items": ItemsTab(self.body, self),
                     "coach": CoachTab(self.body, self), "settings": SettingsTab(self.body, self)}
        self.current = None
        self.show_tab("settings" if not self.settings["api_key"] else "meta")
        self.tabs["meta"].refresh(self.meta)
        self.after(100, self._poll)
        self.after(300, self._ensure_assets)
        self.after(3000, updater.cleanup_old)
        self.after(15000, updater.cleanup_old)
        if self.settings.get("auto_update", True):
            self.after(2000, self.check_updates)

        # --- en jeu : détection des parties et raccourci clavier
        self.watcher = gamewatch.GameWatcher(self._game_started, self._game_ended, time.monotonic)
        self.game_is_tft = False
        self.overlay_opened_by_game = False
        self.match_before_game = None
        self.after(4000, self._watch)
        self.hotkey = None
        self.set_hotkey(self.settings.get("hotkey", True))
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        if self.hotkey:
            self.hotkey.stop()
        self.destroy()

    # --- raccourci clavier global
    def set_hotkey(self, enabled: bool):
        if self.hotkey:
            self.hotkey.stop()
            self.hotkey = None
        if enabled:
            self.hotkey = gamewatch.Hotkey(lambda: self._q.put((self.toggle_overlay, ())))
            self.hotkey.start()
            self.after(500, self._report_hotkey)

    def _report_hotkey(self):
        st = self.tabs["settings"].ingame_status
        if self.hotkey and self.hotkey.failed.is_set():
            st.config(text="Ctrl+Maj+T est déjà utilisé par une autre application.", fg=T.BAD)
        elif self.hotkey and self.hotkey.ok.is_set():
            st.config(text="Raccourci Ctrl+Maj+T actif.", fg=T.GOOD)

    def toggle_overlay(self):
        if self.overlay is None:
            self.open_overlay()
        else:
            self.overlay.toggle_visible()

    # --- détection des parties
    def _watch(self):
        try:
            self.watcher.poll()
        finally:
            self.after(5000, self._watch)

    def _game_started(self):
        def job(log):
            mode = None
            for _ in range(10):  # l'API locale répond quelques secondes après le chargement
                mode = gamewatch.game_mode()
                if mode:
                    break
                time.sleep(3)
            before = None
            try:
                before = self._latest_match_id()
            except Exception:
                pass  # pas de clé ou de Riot ID : seul l'overlay sera géré
            return mode, before

        def done(result):
            mode, self.match_before_game = result
            self.game_is_tft = mode in (None, "TFT")  # sans réponse, on suppose TFT
            if self.game_is_tft and self.settings.get("overlay_auto", True) \
                    and self.watcher.in_game and self.overlay is None:
                self.open_overlay()
                self.overlay_opened_by_game = True

        self.run_job(job, on_log=lambda *a: None, on_done=done, on_error=lambda m: None)

    def _game_ended(self, duration):
        if self.overlay and self.overlay_opened_by_game:
            self.overlay.close()
        self.overlay_opened_by_game = False
        if self.game_is_tft and duration > 180 and self.settings.get("voice_after_game", True):
            self.post_game_coach()

    # --- coach automatique après la partie
    def puuid(self, client: RiotClient, region: str) -> str:
        s = self.settings
        if s.get("puuid") and s.get("puuid_for") == f"{s['riot_id']}@{s['server']}":
            return s["puuid"]
        puuid = client.account(region, s["riot_id"])["puuid"]
        s["puuid"], s["puuid_for"] = puuid, f"{s['riot_id']}@{s['server']}"
        paths.save_settings(s)
        return puuid

    def _latest_match_id(self):
        s = self.settings
        if not s["api_key"] or not s["riot_id"]:
            return None
        _p, region = paths.SERVERS[s["server"]]
        client = RiotClient(s["api_key"])
        ids = client.match_ids(region, self.puuid(client, region), 1)
        return ids[0] if ids else None

    def post_game_coach(self):
        s = self.settings
        coach = self.tabs["coach"]
        if not (s["api_key"] and s["riot_id"] and self.meta):
            return
        _p, region = paths.SERVERS[s["server"]]
        before = self.match_before_game

        def job(log):
            client = RiotClient(s["api_key"])
            puuid = self.puuid(client, region)
            for attempt in range(12):  # Riot publie la partie 1 à 5 min après la fin
                ids = client.match_ids(region, puuid, 1)
                if ids and ids[0] != before:
                    m = client.match(region, ids[0], paths.MY_CACHE)
                    try:
                        board = next(p for p in m["info"]["participants"]
                                     if p.get("puuid") == puuid)
                        assets.download_icons({u["character_id"] for u in board["units"]})
                    except Exception:
                        pass
                    return puuid, m
                log("Partie terminée : en attente de son analyse par Riot…")
                time.sleep(30)
            raise ValueError("Ta dernière partie n'est pas encore disponible chez Riot.")

        def done(result):
            puuid, match = result
            g = advice.analyse_game(match, puuid, self.meta)
            if not g:
                return
            threading.Thread(target=speak, args=(advice.spoken_game(g),), daemon=True).start()
            coach.status.config(text="Dernière partie analysée automatiquement.", fg=T.GOOD)
            coach.run()  # rafraîchit la liste complète (les parties sont déjà en cache)

        self.run_job(job, on_log=lambda m, *_: coach.status.config(text=m, fg=T.MUTED),
                     on_done=done, on_error=lambda m: coach.status.config(text=m, fg=T.MUTED))

    # --- mises à jour de l'application
    def check_updates(self, manual=False):
        st = self.tabs["settings"].update_status
        if manual:
            st.config(text="Recherche…", fg=T.MUTED)

        def done(info):
            if info:
                st.config(text=f"Version {info['version']} disponible.", fg=T.GOLD)
                self.banner.offer(info)
            elif manual:
                st.config(text=f"Tu as déjà la dernière version (v{__version__}).", fg=T.GOOD)

        def error(msg):
            if manual:
                st.config(text=msg, fg=T.BAD)

        self.run_job(lambda log: updater.check(), on_log=lambda *a: None, on_done=done,
                     on_error=error)

    def install_update(self, info):
        if not updater.can_self_update():
            webbrowser.open(info["page"])
            return
        self.banner.downloading()

        def job(log):
            new_exe = updater.download(info, progress=lambda f: log(f))
            updater.install_and_restart(new_exe)

        self.run_job(job, on_log=self.banner.progress, on_done=lambda _r: self._quit_for_update(),
                     on_error=self.banner.failed)

    def _quit_for_update(self):
        if self.overlay:
            self.overlay.close()
        if self.hotkey:
            self.hotkey.stop()  # libère Ctrl+Maj+T pour la nouvelle version
        self.destroy()

    def _build_header(self):
        bar = tk.Frame(self, bg=T.PANEL, padx=S(16), pady=S(10))
        bar.pack(fill="x")
        label(bar, image=self.icons.logo(30), bg=T.PANEL).pack(side="left")
        label(bar, "  TFT Coach", "title", T.FG, bg=T.PANEL).pack(side="left")
        self.tab_buttons = {}
        for key, text in reversed(self.TABS):
            b = label(bar, text, "bold", T.MUTED, bg=T.PANEL, padx=S(12), pady=S(4),
                      cursor="hand2")
            b.pack(side="right")
            b.bind("<Button-1>", lambda e, k=key: self.show_tab(k))
            b.bind("<Enter>", lambda e, k=key, w=b: k != self.current and w.config(fg=T.FG))
            b.bind("<Leave>", lambda e, k=key, w=b: k != self.current and w.config(fg=T.MUTED))
            self.tab_buttons[key] = b
        self.header_line = tk.Frame(self, bg=T.BORDER, height=1)
        self.header_line.pack(fill="x")

    def show_tab(self, key):
        if self.current:
            self.tabs[self.current].pack_forget()
        self.current = key
        self.tabs[key].pack(fill="both", expand=True)
        for k, b in self.tab_buttons.items():
            b.config(fg=T.GOLD if k == key else T.MUTED, bg=T.CARD if k == key else T.PANEL)

    # --- tâches en arrière-plan : le résultat revient dans le fil de l'interface
    def run_job(self, fn, on_log, on_done, on_error):
        def log(*args):
            self._q.put((on_log, args))

        def worker():
            try:
                result = fn(log)
            except (RiotError, ValueError, updater.UpdateError) as e:
                self._q.put((on_error, (str(e),)))
            except Exception as e:  # erreur inattendue : on l'affiche plutôt que planter
                self._q.put((on_error, (f"{type(e).__name__} : {e}",)))
            else:
                self._q.put((on_done, (result,)))

        threading.Thread(target=worker, daemon=True).start()

    def _poll(self):
        try:
            while True:
                cb, args = self._q.get_nowait()
                cb(*args)
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _ensure_assets(self):
        """Au démarrage : récupère noms français et icônes s'ils manquent."""
        if not self.meta:
            return
        if assets.has_index() and not assets.missing_icons(assets.meta_ids(self.meta)):
            return
        self.run_job(lambda log: stats.refresh_assets(self.meta),
                     on_log=lambda *a: None, on_done=lambda _r: self.refresh_icons(),
                     on_error=lambda _m: None)

    def refresh_icons(self):
        self.icons.clear()
        self.tabs["meta"].refresh(self.meta)
        self.tabs["items"].refresh()
        self.tabs["coach"].rerender()
        if self.overlay:
            self.overlay.list.render()
            self.overlay.items.render()

    def set_meta(self, meta):
        self.meta = meta
        self.refresh_icons()

    def open_overlay(self):
        if self.overlay is None:
            self.overlay = OverlayWindow(self)
        else:
            self.overlay.deiconify()
            self.overlay.lift()


def main():
    App().mainloop()
