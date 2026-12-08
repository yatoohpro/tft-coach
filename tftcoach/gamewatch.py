"""Détection d'une partie en cours et raccourci clavier global.

On ne lit jamais le jeu : on regarde seulement si sa fenêtre existe (comme le ferait
la barre des tâches), et on demande le mode de jeu à l'API locale officielle de Riot
(Live Client Data, https://127.0.0.1:2999) pour ne pas réagir aux parties de League.
"""

import json
import ssl
import sys
import threading
import urllib.request

IS_WINDOWS = sys.platform == "win32"
if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32

GAME_WINDOW_CLASS = "RiotWindowClass"
GAME_WINDOW_TITLE = "League of Legends (TM) Client"
LIVE_CLIENT = "https://127.0.0.1:2999/liveclientdata/gamestats"


def game_window_open() -> bool:
    """Vrai si la fenêtre de partie (TFT ou League) est ouverte."""
    if not IS_WINDOWS:
        return False
    return bool(user32.FindWindowW(GAME_WINDOW_CLASS, None)
                or user32.FindWindowW(None, GAME_WINDOW_TITLE))


def game_mode() -> str | None:
    """'TFT', 'CLASSIC', 'ARAM'… ou None si l'API locale ne répond pas encore."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # certificat auto-signé de Riot, sur ta propre machine
    try:
        with urllib.request.urlopen(LIVE_CLIENT, context=ctx, timeout=2) as resp:
            return json.loads(resp.read().decode("utf-8")).get("gameMode")
    except Exception:
        return None


# ------------------------------------------------------------------ raccourci

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012


class Hotkey(threading.Thread):
    """Raccourci clavier global (Ctrl+Maj+T par défaut), actif même quand le jeu a le focus."""

    def __init__(self, callback, key: str = "T", mods: int = MOD_CONTROL | MOD_SHIFT):
        super().__init__(daemon=True)
        self.callback, self.vk, self.mods = callback, ord(key.upper()), mods | MOD_NOREPEAT
        self.ok = threading.Event()
        self.failed = threading.Event()

    def run(self):
        if not IS_WINDOWS or not user32.RegisterHotKey(None, 1, self.mods, self.vk):
            self.failed.set()  # déjà pris par une autre application
            return
        self.ok.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self.callback()
        user32.UnregisterHotKey(None, 1)

    def stop(self):
        if self.ok.is_set() and self.native_id:
            user32.PostThreadMessageW(self.native_id, WM_QUIT, 0, 0)


class GameWatcher:
    """Appelle on_start(mode) / on_end(durée en s) quand une partie commence / se termine.
    `poll()` est appelée régulièrement depuis l'interface (toutes les 5 s)."""

    def __init__(self, on_start, on_end, clock):
        self.on_start, self.on_end, self.clock = on_start, on_end, clock
        self.in_game = False
        self.started_at = 0.0

    def poll(self, window_open: bool | None = None):
        open_now = game_window_open() if window_open is None else window_open
        if open_now and not self.in_game:
            self.in_game = True
            self.started_at = self.clock()
            self.on_start()
        elif not open_now and self.in_game:
            self.in_game = False
            self.on_end(self.clock() - self.started_at)
