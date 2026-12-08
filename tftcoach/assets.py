"""Noms français et icônes des champions, objets, augments et synergies.

Les données viennent de CommunityDragon (extraction des fichiers du jeu). On en garde
un index compact (assets.json) et les icônes utilisées, en cache dans le dossier de l'appli.
"""

import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import paths

CDRAGON_JSON = "https://raw.communitydragon.org/latest/cdragon/tft/fr_fr.json"
CDRAGON_GAME = "https://raw.communitydragon.org/latest/game/"
INDEX_FILE = paths.APP_DIR / "assets.json"
ICON_DIR = paths.APP_DIR / "icons"
USER_AGENT = "TFTCoach (application de bureau)"

_index: dict | None = None


# ------------------------------------------------------------------- noms

_PREFIX = re.compile(r"^(?:DA_(?:\d+_)?|TFT\d*_)(?:Item_|Augment_)?")


def base_key(api: str) -> str:
    """Identifiant sans préfixe de set : 'TFT17_Nasus' et 'DA_Nasus19' -> 'nasus'."""
    s = _PREFIX.sub("", api)
    if api.startswith("DA_"):  # depuis le set 19, Riot écrit DA_<Nom><numéro du set>
        m = re.match(r"^(.*?)\d+(_.*)?$", s)
        if m:
            s = m.group(1) + (m.group(2) or "")
    return s.lower()


def clean(name: str) -> str:
    """Nom lisible de secours : 'TFT14_Jinx' -> 'Jinx', 'DA_SteadfastHeart' -> 'Steadfast Heart'."""
    s = _PREFIX.sub("", name)
    if name.startswith("DA_"):
        s = re.sub(r"\d+(?=_|$)", "", s)
    s = s.replace("_", " ")
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s).strip() or name


def _load() -> dict:
    global _index
    if _index is None:
        try:
            _index = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            _index = {}
        if "entries" not in _index:  # fichier absent ou ancien format
            _index = {"entries": {}, "alias": {}}
    return _index


def reload():
    global _index
    _index = None
    _load()


def has_index() -> bool:
    return bool(_load()["entries"])


def info(api: str) -> dict | None:
    idx = _load()
    e = idx["entries"].get(api)
    if e is None:  # identifiant inconnu (nouveau set) : version la plus récente du même nom
        alias = idx["alias"].get(base_key(api))
        e = idx["entries"].get(alias) if alias else None
    return e


def name(api: str) -> str:
    i = info(api)
    return i["name"] if i and i.get("name") else clean(api)


def cost(api: str) -> int | None:
    i = info(api)
    return i.get("cost") if i else None


def comp_title(comp: dict) -> str:
    trait, carry = comp["key"]
    return f"{name(trait)} – {name(carry)}"


# ---------------------------------------------------------------- téléchargement

def _get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _icon_path(p: str | None) -> str | None:
    if not p:
        return None
    return re.sub(r"\.(tex|dds)$", ".png", p.lower())


def build_index(data: dict) -> dict:
    idx: dict[str, dict] = {}
    sets = list(data.get("sets", {}).values()) + list(data.get("setData", []))
    for s in sets:
        for c in s.get("champions", []):
            api = c.get("apiName")
            if not api:
                continue
            if api in idx and not c.get("traits"):
                continue  # garder la version « jouable » (avec synergies)
            idx[api] = {"kind": "unit", "name": c.get("name") or clean(api),
                        "cost": c.get("cost"),
                        "icon": _icon_path(c.get("tileIcon") or c.get("squareIcon"))}
        for t in s.get("traits", []):
            if t.get("apiName"):
                idx[t["apiName"]] = {"kind": "trait", "name": t.get("name") or clean(t["apiName"]),
                                     "icon": _icon_path(t.get("icon"))}
    for it in data.get("items", []):
        api = it.get("apiName")
        if api:
            idx[api] = {"kind": "augment" if it.get("isAugment") else "item",
                        "name": it.get("name") or clean(api), "icon": _icon_path(it.get("icon"))}

    # alias : nom sans préfixe -> identifiant du set le plus récent (champions et synergies)
    def set_number(api):
        m = re.match(r"^TFT(\d+)_", api)
        return int(m.group(1)) if m else 0

    alias: dict[str, str] = {}
    for api, e in idx.items():
        if e["kind"] not in ("unit", "trait") or not e.get("icon"):
            continue
        k = base_key(api)
        if k not in alias or set_number(api) > set_number(alias[k]):
            alias[k] = api
    return {"entries": idx, "alias": alias}


def update_index(progress=lambda msg: None) -> None:
    progress("Téléchargement des noms et icônes du jeu (CommunityDragon)…")
    data = json.loads(_get(CDRAGON_JSON, timeout=180).decode("utf-8"))
    idx = build_index(data)
    INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    INDEX_FILE.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    reload()


def icon_file(api: str) -> Path:
    return ICON_DIR / (re.sub(r"[^A-Za-z0-9_.-]", "_", api) + ".png")


def missing_icons(apis) -> list[str]:
    out = []
    for api in set(apis):
        i = info(api)
        if i and i.get("icon") and not icon_file(api).exists():
            out.append(api)
    return out


def download_icons(apis, progress=lambda done, total: None) -> int:
    todo = missing_icons(apis)
    if not todo:
        return 0
    ICON_DIR.mkdir(parents=True, exist_ok=True)

    def fetch(api):
        try:
            icon_file(api).write_bytes(_get(CDRAGON_GAME + info(api)["icon"], timeout=30))
            return True
        except Exception:  # icône absente : l'interface affichera un remplaçant
            return False

    done = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for _ in pool.map(fetch, todo):
            done += 1
            progress(done, len(todo))
    return len(todo)


def meta_ids(meta: dict | None) -> set[str]:
    """Tous les identifiants (champions, objets, augments, synergies) d'un fichier méta."""
    ids: set[str] = set()
    for c in (meta or {}).get("comps", []):
        ids.update(c["key"])
        ids.update(c["carry"]["items"])
        for u in c.get("core", []):
            ids.add(u["id"])
            ids.update(u["items"])
        ids.update(t["id"] for t in c.get("traits", []))
        ids.update(a["id"] for a in c.get("augments", []))
    return ids
