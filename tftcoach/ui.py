"""Interface : fenêtre principale à onglets + overlay toujours au premier plan."""

import queue
import subprocess
import threading
import tkinter as tk
import webbrowser
from tkinter import ttk

from . import __version__, advice, paths, stats
from .riot import RiotClient, RiotError

BG = "#14161c"
CARD = "#1e2129"
FG = "#e6e6e6"
MUTED = "#8a90a0"
GOLD = "#e8b64c"
GOOD, MID, BAD = "#5cc98a", "#d9c25a", "#d9725a"
FONT = ("Segoe UI", 9)
FONT_B = ("Segoe UI", 9, "bold")
FONT_T = ("Segoe UI", 10, "bold")


def comp_color(avg: float) -> str:
    return GOOD if avg <= 4.0 else MID if avg <= 4.5 else BAD


def game_color(place: float) -> str:
    return GOOD if place <= 3 else MID if place <= 4.5 else BAD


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


def flat_button(parent, text, command, primary=False, **kw):
    return tk.Button(parent, text=text, command=command, relief="flat", cursor="hand2",
                     bg=GOLD if primary else CARD, fg="#000" if primary else FG,
                     activebackground=GOLD if primary else "#2a2e38", padx=10, pady=2, **kw)


# ============================================================== liste de compos

class CompList(tk.Frame):
    """Liste filtrable de compos, cliquables pour voir le détail."""

    def __init__(self, parent, width: int):
        super().__init__(parent, bg=BG)
        self.width = width
        self.meta: dict = {}
        self.expanded: set[str] = set()

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=4, pady=4)
        tk.Label(row, text="Filtrer :", bg=BG, fg=MUTED, font=FONT).pack(side="left")
        self.query = tk.StringVar()
        self.query.trace_add("write", lambda *_: self.render())
        tk.Entry(row, textvariable=self.query, bg=CARD, fg=FG, insertbackground=FG,
                 relief="flat", font=FONT).pack(side="left", fill="x", expand=True,
                                                padx=(6, 0), ipady=2)

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0)
        sb = tk.Scrollbar(body, orient="vertical", command=self.canvas.yview, width=8)
        self.inner = tk.Frame(self.canvas, bg=BG)
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self.win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        # molette : seulement quand la souris est au-dessus de cette liste
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _wheel(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120), "units")

    def set_meta(self, meta: dict | None):
        self.meta = meta or {}
        self.render()

    def _visible(self, comp: dict) -> bool:
        q = self.query.get().lower().split()
        if not q:
            return True
        hay = " ".join([comp["name"], *comp.get("traits", []),
                        *(u["unit"] for u in comp.get("core_units", []))]).lower()
        return all(w in hay for w in q)

    def render(self):
        for w in self.inner.winfo_children():
            w.destroy()
        if not self.meta:
            tk.Label(self.inner, text="Pas encore de stats.\nVa dans Paramètres et clique sur "
                     "« Mettre à jour les stats ».", bg=BG, fg=MUTED, font=FONT,
                     justify="center").pack(pady=20)
            return
        comps = [c for c in self.meta.get("comps", []) if self._visible(c)]
        if not comps:
            tk.Label(self.inner, text="Aucune compo.", bg=BG, fg=MUTED, font=FONT).pack(pady=10)
        for rank, comp in enumerate(comps, 1):
            self._card(rank, comp)
        self.canvas.yview_moveto(0)

    def _card(self, rank: int, comp: dict):
        card = tk.Frame(self.inner, bg=CARD, padx=8, pady=5)
        card.pack(fill="x", pady=2, padx=2)
        head = tk.Frame(card, bg=CARD)
        head.pack(fill="x")
        name = tk.Label(head, text=f"{rank}. {comp['name']}", bg=CARD, fg=FG, font=FONT_B)
        name.pack(side="left")
        avg = tk.Label(head, text=f"{comp['avg_place']:.2f}", bg=CARD,
                       fg=comp_color(comp["avg_place"]), font=FONT_B)
        avg.pack(side="right")
        stats_lbl = tk.Label(card, text=f"Top 4 {comp['top4']:.0f}% · Top 1 {comp['win']:.0f}% · "
                                        f"{comp['games']} parties",
                             bg=CARD, fg=MUTED, font=("Segoe UI", 8), anchor="w")
        stats_lbl.pack(fill="x")

        if comp["name"] in self.expanded:
            self._details(card, comp)

        def toggle(_e, n=comp["name"]):
            self.expanded ^= {n}
            y = self.canvas.yview()[0]
            self.render()
            self.canvas.update_idletasks()
            self.canvas.yview_moveto(y)

        for w in (card, head, name, avg, stats_lbl):
            w.bind("<Button-1>", toggle)
            w.configure(cursor="hand2")

    def _details(self, card: tk.Frame, comp: dict):
        def section(title, lines):
            lines = [l for l in lines if l]
            if not lines:
                return
            tk.Label(card, text=title, bg=CARD, fg=GOLD, font=FONT_B, anchor="w").pack(
                fill="x", pady=(5, 0))
            for line in lines:
                tk.Label(card, text=line, bg=CARD, fg=FG, font=FONT, anchor="w", justify="left",
                         wraplength=self.width - 60).pack(fill="x")

        c = comp["carry"]
        section("Carry", [f"{c['unit']} : {', '.join(c['items'])}"])
        section("Champions clés", [
            u["unit"] + (f"  ({', '.join(u['items'][:3])})" if u["items"] else "")
            for u in comp.get("core_units", []) if u["unit"] != c["unit"]])
        section("Synergies", [" · ".join(comp.get("traits", []))])
        if comp.get("avg_level"):
            section("Niveau final moyen", [str(comp["avg_level"])])
        section("Meilleurs augments", [
            f"{a['name']}  — {a['avg_place']:.2f} ({a['games']} parties)"
            for a in comp.get("augments", [])])


# ====================================================================== overlay

class OverlayWindow(tk.Toplevel):
    """Petite fenêtre sans bordure, toujours au premier plan, déplaçable."""
    WIDTH = 330

    def __init__(self, app: "App"):
        super().__init__(app)
        self.app = app
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.95)
        self.configure(bg=BG)
        self.geometry(app.settings.get("overlay_geometry") or "330x560+40+120")
        self.collapsed = False

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=8, pady=(6, 2))
        title = tk.Label(bar, text="TFT Coach", bg=BG, fg=GOLD, font=FONT_T)
        title.pack(side="left")
        for txt, cmd in (("✕", self.close), ("—", self.toggle)):
            b = tk.Label(bar, text=txt, bg=BG, fg=MUTED, font=FONT_B, cursor="hand2", padx=6)
            b.pack(side="right")
            b.bind("<Button-1>", lambda e, c=cmd: c())
            b.bind("<Enter>", lambda e, w=b: w.config(fg=FG))
            b.bind("<Leave>", lambda e, w=b: w.config(fg=MUTED))
        for w in (bar, title):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)

        self.list = CompList(self, self.WIDTH)
        self.list.pack(fill="both", expand=True, padx=4, pady=(0, 6))
        self.list.set_meta(app.meta)

    def _drag_start(self, e):
        self._dx, self._dy = e.x_root - self.winfo_x(), e.y_root - self.winfo_y()

    def _drag_move(self, e):
        self.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def toggle(self):
        self.collapsed = not self.collapsed
        if self.collapsed:
            self._h = self.winfo_height()
            self.list.pack_forget()
            self.geometry(f"{self.WIDTH}x34")
        else:
            self.list.pack(fill="both", expand=True, padx=4, pady=(0, 6))
            self.geometry(f"{self.WIDTH}x{getattr(self, '_h', 560)}")

    def close(self):
        if not self.collapsed:
            self.app.settings["overlay_geometry"] = self.geometry()
            paths.save_settings(self.app.settings)
        self.app.overlay = None
        self.destroy()


# ======================================================================= onglets

class MetaTab(tk.Frame):
    def __init__(self, parent, app: "App"):
        super().__init__(parent, bg=BG)
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=10, pady=(10, 0))
        self.info = tk.Label(top, text="", bg=BG, fg=MUTED, font=FONT, anchor="w")
        self.info.pack(side="left", fill="x", expand=True)
        flat_button(top, "Ouvrir l'overlay en jeu", app.open_overlay, primary=True).pack(
            side="right")
        tk.Label(self, text="L'overlay reste au-dessus du jeu si TFT est en mode "
                 "« Fenêtré sans bordure ».", bg=BG, fg=MUTED, font=("Segoe UI", 8),
                 anchor="w").pack(fill="x", padx=10)
        self.list = CompList(self, 600)
        self.list.pack(fill="both", expand=True, padx=6, pady=6)

    def set_meta(self, meta):
        self.list.set_meta(meta)
        if meta:
            self.info.config(text=f"Set {meta.get('set')} · {meta.get('matches')} parties "
                                  f"Challenger/GM · mises à jour le {meta.get('generated_at')}")
        else:
            self.info.config(text="Aucune stat pour l'instant.")


class CoachTab(tk.Frame):
    def __init__(self, parent, app: "App"):
        super().__init__(parent, bg=BG)
        self.app = app
        self.summary_text = ""

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=10, pady=10)
        tk.Label(top, text="Riot ID", bg=BG, fg=MUTED).pack(side="left")
        self.riot_id = tk.StringVar(value=app.settings["riot_id"])
        e = tk.Entry(top, textvariable=self.riot_id, width=22, bg=CARD, fg=FG,
                     insertbackground=FG, relief="flat")
        e.pack(side="left", padx=(6, 10), ipady=3)
        e.bind("<Return>", lambda _e: self.run())
        tk.Label(top, text="Parties", bg=BG, fg=MUTED).pack(side="left", padx=(0, 4))
        self.count = tk.IntVar(value=app.settings["coach_games"])
        tk.Spinbox(top, from_=1, to=20, textvariable=self.count, width=4, bg=CARD, fg=FG,
                   relief="flat", buttonbackground=CARD).pack(side="left")
        self.btn = flat_button(top, "Analyser", self.run, primary=True)
        self.btn.pack(side="right")
        self.voice_btn = flat_button(top, "🔊 Écouter", self.read_aloud, state="disabled")
        self.voice_btn.pack(side="right", padx=6)

        self.status = tk.Label(self, text="Le serveur se règle dans Paramètres.", bg=BG,
                               fg=MUTED, anchor="w", font=FONT)
        self.status.pack(fill="x", padx=10)

        frame = tk.Frame(self, bg=BG)
        frame.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        self.out = tk.Text(frame, bg=BG, fg=FG, relief="flat", wrap="word",
                           font=("Segoe UI", 10), padx=4, cursor="arrow")
        sb = tk.Scrollbar(frame, command=self.out.yview)
        self.out.configure(yscrollcommand=sb.set, state="disabled")
        self.out.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for tag, opts in {
            "h1": {"font": ("Segoe UI", 13, "bold"), "foreground": GOLD, "spacing3": 4},
            "h2": {"font": ("Segoe UI", 10, "bold"), "spacing1": 10},
            "muted": {"foreground": MUTED, "font": ("Segoe UI", 9)},
            "tip": {"lmargin1": 12, "lmargin2": 24, "spacing1": 2},
            "good": {"foreground": GOOD, "font": ("Segoe UI", 10, "bold")},
            "mid": {"foreground": MID, "font": ("Segoe UI", 10, "bold")},
            "bad": {"foreground": BAD, "font": ("Segoe UI", 10, "bold")},
        }.items():
            self.out.tag_configure(tag, **opts)

    def _write(self, text, *tags):
        self.out.configure(state="normal")
        self.out.insert("end", text, tags)
        self.out.configure(state="disabled")

    @staticmethod
    def _tag(place):
        return {GOOD: "good", MID: "mid", BAD: "bad"}[game_color(place)]

    def run(self):
        if not self.app.meta:
            self.status.config(text="Il faut d'abord des stats méta : Paramètres → "
                                    "« Mettre à jour les stats ».")
            return
        s = self.app.settings
        s["riot_id"] = self.riot_id.get().strip()
        s["coach_games"] = int(self.count.get())
        paths.save_settings(s)
        platform, region = paths.SERVERS[s["server"]]
        count = s["coach_games"]
        self.btn.config(state="disabled")
        self.voice_btn.config(state="disabled")

        def job(log):
            client = RiotClient(s["api_key"], log=log)
            log("Recherche du compte…")
            puuid = client.account(region, s["riot_id"])["puuid"]
            matches = []
            for mid in client.match_ids(region, puuid, count * 2):
                log(f"Téléchargement de tes parties… {len(matches)}/{count}")
                m = client.match(region, mid, paths.MY_CACHE)
                if m.get("info", {}).get("queue_id") == stats.RANKED_QUEUE_ID:
                    matches.append(m)
                if len(matches) >= count:
                    break
            return puuid, matches

        self.app.run_job(job, on_log=lambda m: self.status.config(text=m),
                         on_done=lambda r: self.show(*r), on_error=self._error)

    def _error(self, msg):
        self.status.config(text=f"Erreur : {msg}")
        self.btn.config(state="normal")

    def show(self, puuid, matches):
        meta = self.app.meta
        games = [g for g in (advice.analyse_game(m, puuid, meta) for m in matches) if g]
        s = advice.summarize(games)
        self.summary_text = advice.spoken_summary(s)

        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.configure(state="disabled")
        self._write("Résumé\n", "h1")
        if not games:
            self._write("Aucune partie classée trouvée.\n")
        else:
            self._write("Placement moyen  ")
            self._write(f"{s['avg_place']:.2f}", self._tag(s["avg_place"]))
            self._write(f"   ·   Top 4 {s['top4']} %   ·   {s['wins']} victoire(s)\n")
            self._write("Compos les plus jouées : " +
                    ", ".join(f"{c} ({k})" for c, k in s["comps"]) + "\n", "muted")
            self._write("\n" + self.summary_text + "\n")
            if any(g["set"] != meta.get("set") for g in games):
                self._write("\nCertaines parties viennent d'un autre set que les stats méta : "
                        "leurs conseils sont moins fiables.\n", "muted")
        for i, g in enumerate(games, 1):
            self._write(f"\nPartie {i} : ", "h2")
            self._write(f"{g['placement']}e", self._tag(g["placement"]))
            self._write(f"   {g['comp']}   ·   niveau {g['level']}\n", "h2")
            if g["augments"]:
                self._write("Augments : " + ", ".join(g["augments"]) + "\n", "muted")
            if g["tips"]:
                for _cat, tip in g["tips"]:
                    self._write(f"• {tip}\n", "tip")
            elif g["placement"] <= 4:
                self._write("• Rien à redire, bien joué.\n", "tip")
            else:
                self._write("• Pas d'erreur évidente sur le plateau final : regarde plutôt ton "
                        "économie et tes PV en milieu de partie.\n", "tip")

        self.status.config(text=f"{len(games)} partie(s) analysée(s).")
        self.btn.config(state="normal")
        self.voice_btn.config(state="normal" if games else "disabled")

    def read_aloud(self):
        if self.summary_text:
            threading.Thread(target=speak, args=(self.summary_text,), daemon=True).start()


class SettingsTab(tk.Frame):
    def __init__(self, parent, app: "App"):
        super().__init__(parent, bg=BG)
        self.app = app
        s = app.settings
        pad = {"padx": 14, "sticky": "w"}

        def label(text, row, **kw):
            tk.Label(self, text=text, bg=BG, fg=kw.pop("fg", FG), font=kw.pop("font", FONT),
                     justify="left", **kw).grid(row=row, column=0, columnspan=3, pady=(12, 2),
                                                **pad)

        label("Clé API Riot", 0, font=FONT_T, fg=GOLD)
        self.key = tk.StringVar(value=s["api_key"])
        self.key_entry = tk.Entry(self, textvariable=self.key, width=52, show="•", bg=CARD,
                                  fg=FG, insertbackground=FG, relief="flat")
        self.key_entry.grid(row=1, column=0, columnspan=2, ipady=3, **pad)
        self.show_key = tk.BooleanVar()
        tk.Checkbutton(self, text="Afficher", variable=self.show_key, bg=BG, fg=MUTED,
                       selectcolor=CARD, activebackground=BG,
                       command=lambda: self.key_entry.config(
                           show="" if self.show_key.get() else "•")).grid(row=1, column=2,
                                                                          sticky="w")
        link = tk.Label(self, text="Obtenir une clé gratuite sur developer.riotgames.com ↗",
                        bg=BG, fg="#7aa7ff", font=FONT, cursor="hand2")
        link.grid(row=2, column=0, columnspan=3, **pad)
        link.bind("<Button-1>", lambda e: webbrowser.open("https://developer.riotgames.com"))
        tk.Label(self, text="La clé de développement expire toutes les 24 h : "
                 "recolle-la ici avant chaque mise à jour.", bg=BG, fg=MUTED,
                 font=("Segoe UI", 8)).grid(row=3, column=0, columnspan=3, **pad)

        label("Serveur", 4, font=FONT_T, fg=GOLD)
        self.server = tk.StringVar(value=s["server"])
        ttk.Combobox(self, textvariable=self.server, values=list(paths.SERVERS), width=8,
                     state="readonly").grid(row=5, column=0, **pad)

        label("Stats méta", 6, font=FONT_T, fg=GOLD)
        row = tk.Frame(self, bg=BG)
        row.grid(row=7, column=0, columnspan=3, **pad)
        tk.Label(row, text="Joueurs Challenger/GM", bg=BG, fg=FG, font=FONT).pack(side="left")
        self.players = tk.IntVar(value=s["players"])
        tk.Spinbox(row, from_=10, to=300, increment=10, textvariable=self.players, width=5,
                   bg=CARD, fg=FG, relief="flat", buttonbackground=CARD).pack(side="left",
                                                                            padx=(6, 16))
        tk.Label(row, text="Parties max", bg=BG, fg=FG, font=FONT).pack(side="left")
        self.matches = tk.IntVar(value=s["matches"])
        tk.Spinbox(row, from_=50, to=2000, increment=50, textvariable=self.matches, width=6,
                   bg=CARD, fg=FG, relief="flat", buttonbackground=CARD).pack(side="left",
                                                                            padx=6)
        tk.Label(self, text="Environ 10 minutes pour 400 parties (limite de l'API). "
                 "Les parties déjà téléchargées sont gardées.", bg=BG, fg=MUTED,
                 font=("Segoe UI", 8)).grid(row=8, column=0, columnspan=3, **pad)

        btns = tk.Frame(self, bg=BG)
        btns.grid(row=9, column=0, columnspan=3, pady=(12, 4), **pad)
        self.update_btn = flat_button(btns, "Mettre à jour les stats", self.update_meta,
                                      primary=True)
        self.update_btn.pack(side="left")
        flat_button(btns, "Enregistrer", self.save).pack(side="left", padx=8)

        self.bar = ttk.Progressbar(self, length=420, maximum=1.0)
        self.bar.grid(row=10, column=0, columnspan=3, pady=4, **pad)
        self.status = tk.Label(self, text="", bg=BG, fg=MUTED, font=FONT)
        self.status.grid(row=11, column=0, columnspan=3, **pad)

        tk.Label(self, text=f"TFT Coach v{__version__} · données dans {paths.APP_DIR}",
                 bg=BG, fg=MUTED, font=("Segoe UI", 8)).grid(row=12, column=0, columnspan=3,
                                                             pady=(30, 0), **pad)

    def save(self):
        s = self.app.settings
        s["api_key"] = self.key.get().strip()
        s["server"] = self.server.get()
        s["players"] = int(self.players.get())
        s["matches"] = int(self.matches.get())
        paths.save_settings(s)
        self.status.config(text="Réglages enregistrés.")

    def update_meta(self):
        self.save()
        s = self.app.settings
        platform, region = paths.SERVERS[s["server"]]
        self.update_btn.config(state="disabled")
        self.bar["value"] = 0

        def job(log):
            client = RiotClient(s["api_key"], log=log)
            return stats.update_meta(client, platform, region, s["players"], s["matches"],
                                     progress=lambda msg, frac: log(msg, frac))

        def done(meta):
            self.update_btn.config(state="normal")
            self.status.config(text=f"{len(meta['comps'])} compos calculées sur "
                                    f"{meta['matches']} parties.")
            self.app.set_meta(meta)

        def error(msg):
            self.update_btn.config(state="normal")
            self.status.config(text=f"Erreur : {msg}")

        self.app.run_job(job, on_log=self._log, on_done=done, on_error=error)

    def _log(self, msg, frac=None):
        self.status.config(text=msg)
        if frac is not None:
            self.bar["value"] = frac


# ===================================================================== appli

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TFT Coach")
        self.configure(bg=BG)
        self.geometry("680x720")
        self.minsize(560, 480)
        self.settings = paths.load_settings()
        self.meta = stats.load_meta()
        self.overlay: OverlayWindow | None = None
        self._q: queue.Queue = queue.Queue()

        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=CARD, foreground=MUTED, padding=(14, 6),
                        borderwidth=0)
        style.map("TNotebook.Tab", background=[("selected", BG)],
                  foreground=[("selected", GOLD)])
        style.configure("Horizontal.TProgressbar", background=GOLD, troughcolor=CARD,
                        borderwidth=0)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        self.meta_tab = MetaTab(nb, self)
        self.coach_tab = CoachTab(nb, self)
        self.settings_tab = SettingsTab(nb, self)
        nb.add(self.meta_tab, text="Compos méta")
        nb.add(self.coach_tab, text="Coach après-partie")
        nb.add(self.settings_tab, text="Paramètres")
        self.notebook = nb
        self.meta_tab.set_meta(self.meta)
        if not self.settings["api_key"]:
            nb.select(self.settings_tab)

        self.after(100, self._poll)

    # tâches en arrière-plan : le résultat revient dans le fil de l'interface
    def run_job(self, fn, on_log, on_done, on_error):
        def log(*args):
            self._q.put((on_log, args))

        def worker():
            try:
                result = fn(log)
            except (RiotError, ValueError) as e:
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

    def set_meta(self, meta):
        self.meta = meta
        self.meta_tab.set_meta(meta)
        if self.overlay:
            self.overlay.list.set_meta(meta)

    def open_overlay(self):
        if self.overlay is None:
            self.overlay = OverlayWindow(self)
        else:
            self.overlay.deiconify()
            self.overlay.lift()


def main():
    App().mainloop()
