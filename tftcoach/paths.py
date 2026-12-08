"""Emplacements des données et réglages de l'utilisateur."""

import json
import os
from pathlib import Path

APP_DIR = Path(os.environ.get("TFTCOACH_HOME")
               or Path(os.environ.get("APPDATA", Path.home())) / "TFTCoach")
META_FILE = APP_DIR / "comps.json"
META_CACHE = APP_DIR / "matches"
MY_CACHE = APP_DIR / "my_matches"
SETTINGS_FILE = APP_DIR / "settings.json"

SERVERS = {  # libellé : (platform, region)
    "EUW": ("euw1", "europe"), "EUNE": ("eun1", "europe"), "TR": ("tr1", "europe"),
    "NA": ("na1", "americas"), "BR": ("br1", "americas"), "LAN": ("la1", "americas"),
    "KR": ("kr", "asia"), "JP": ("jp1", "asia"), "OCE": ("oc1", "sea"),
}

DEFAULTS = {
    "api_key": "",
    "riot_id": "",
    "server": "EUW",
    "players": 100,
    "matches": 400,
    "coach_games": 10,
    "overlay_geometry": "",
    "auto_update": True,
    "overlay_auto": True,
    "hotkey": True,
    "voice_after_game": True,
}


def load_settings() -> dict:
    s = dict(DEFAULTS)
    try:
        s.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    if not s["api_key"]:
        s["api_key"] = os.environ.get("RIOT_API_KEY", "")
    return s


def save_settings(s: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(s, indent=2), encoding="utf-8")
