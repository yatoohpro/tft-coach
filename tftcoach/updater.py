"""Mises à jour automatiques à partir des releases GitHub.

Principe : on télécharge le nouvel exe à côté de l'actuel, on renomme l'exe en cours
(Windows l'autorise, contrairement à l'écraser), on met le nouveau à sa place, on le lance
et on quitte. Au démarrage suivant, l'ancien fichier est supprimé.
"""

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

from . import __version__

REPO = "yatoohpro/tft-coach"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
ASSET_NAME = "TFTCoach.exe"
USER_AGENT = "TFTCoach (application de bureau)"


class UpdateError(Exception):
    pass


def parse_version(v: str) -> tuple[int, ...]:
    """'v0.10.2' -> (0, 10, 2). Les parties non numériques sont ignorées."""
    parts = []
    for p in v.strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def can_self_update() -> bool:
    """Seul l'exécutable (et pas `python main.py`) sait se remplacer lui-même."""
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def current_exe() -> Path:
    return Path(sys.executable).resolve()


def check() -> dict | None:
    """Retourne {version, url, size, notes, page} si une version plus récente existe."""
    req = urllib.request.Request(API_LATEST, headers={"User-Agent": USER_AGENT,
                                                      "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            rel = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        raise UpdateError(f"Impossible de vérifier les mises à jour ({type(e).__name__}).")
    tag = rel.get("tag_name", "")
    if not tag or not is_newer(tag):
        return None
    asset = next((a for a in rel.get("assets", []) if a.get("name") == ASSET_NAME), None)
    if not asset:
        return None
    return {"version": tag.lstrip("vV"), "url": asset["browser_download_url"],
            "size": asset.get("size", 0), "notes": rel.get("body") or "",
            "page": rel.get("html_url") or RELEASES_PAGE}


def download(info: dict, progress=lambda frac: None) -> Path:
    exe = current_exe()
    target = exe.with_name(exe.stem + ".new.exe")
    req = urllib.request.Request(info["url"], headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(target, "wb") as out:
            total = int(resp.headers.get("Content-Length") or info["size"] or 0)
            done = 0
            while chunk := resp.read(256 * 1024):
                out.write(chunk)
                done += len(chunk)
                if total:
                    progress(done / total)
    except PermissionError:
        raise UpdateError("Pas le droit d'écrire dans le dossier de l'application. "
                          "Télécharge la nouvelle version depuis GitHub.")
    except Exception as e:
        target.unlink(missing_ok=True)
        raise UpdateError(f"Téléchargement interrompu ({type(e).__name__}).")
    if info["size"] and target.stat().st_size != info["size"]:
        target.unlink(missing_ok=True)
        raise UpdateError("Le fichier téléchargé est incomplet. Réessaie plus tard.")
    with open(target, "rb") as f:
        if f.read(2) != b"MZ":  # tout exécutable Windows commence par « MZ »
            target.unlink(missing_ok=True)
            raise UpdateError("Le fichier téléchargé n'est pas un exécutable valide.")
    return target


def install_and_restart(new_exe: Path) -> None:
    """Remplace l'exe en cours par new_exe puis lance la nouvelle version.
    L'appelant doit quitter l'application juste après."""
    exe = current_exe()
    old = exe.with_name(exe.stem + ".old.exe")
    try:
        old.unlink(missing_ok=True)
        exe.rename(old)
    except OSError:
        raise UpdateError("Impossible de remplacer l'application (dossier protégé ?).")
    try:
        new_exe.rename(exe)
    except OSError:
        old.rename(exe)  # on remet l'ancienne version en place
        raise UpdateError("Impossible d'installer la nouvelle version.")
    env = dict(os.environ)
    # sinon la nouvelle version réutiliserait le dossier temporaire de l'ancienne
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    for k in [k for k in env if k.startswith("_PYI") or k == "_MEIPASS2"]:
        env.pop(k)
    subprocess.Popen([str(exe)], env=env, close_fds=True,
                     creationflags=subprocess.DETACHED_PROCESS
                     | subprocess.CREATE_NEW_PROCESS_GROUP)


def cleanup_old() -> None:
    """Supprime l'ancienne version laissée par une mise à jour précédente."""
    if not can_self_update():
        return
    exe = current_exe()
    for leftover in (exe.with_name(exe.stem + ".old.exe"), exe.with_name(exe.stem + ".new.exe")):
        try:
            leftover.unlink(missing_ok=True)
        except OSError:
            pass  # encore verrouillé : on réessaiera au prochain démarrage
