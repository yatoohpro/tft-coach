"""Noms français et icônes des champions, objets, augments et synergies.

Sources :
- Data Dragon (officiel Riot) : le set en cours, avec exactement les identifiants des parties ;
- CommunityDragon : les anciens sets, en secours.
On en garde un index compact (assets.json) et les icônes utilisées, en cache.
"""

import hashlib
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import paths

DDRAGON = "https://ddragon.leagueoflegends.com"
DDRAGON_FILES = ("tft-champion", "tft-trait", "tft-item", "tft-augments")
CDRAGON_JSON = "https://raw.communitydragon.org/latest/cdragon/tft/fr_fr.json"
INDEX_VERSION = 4  # à augmenter si le format d'assets.json change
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
        if _index.get("version") != INDEX_VERSION:  # absent ou ancien format
            _index = {"version": INDEX_VERSION, "entries": {}, "alias": {}}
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


def recipes() -> tuple[list[str], dict[tuple[str, str], str]]:
    """Recettes d'objets du set en cours : (composants, {(composant1, composant2): objet})."""
    idx = _load()
    entries = idx["entries"]
    pool = idx.get("current_items") or [a for a in entries if a.startswith("TFT_Item_")]
    table: dict[tuple[str, str], str] = {}
    for api in pool:
        r = entries.get(api, {}).get("recipe")
        if r:
            a, b = sorted(r)
            table.setdefault((a, b), api)
    order = ["BFSword", "RecurveBow", "NeedlesslyLargeRod", "TearOfTheGoddess", "ChainVest",
             "NegatronCloak", "GiantsBelt", "SparringGloves", "Spatula", "FryingPan"]

    def rank(c):
        return next((i for i, o in enumerate(order) if c.endswith(o)), len(order)), c

    comps = sorted({c for pair in table for c in pair}, key=rank)
    return comps, table


def comp_title(comp: dict) -> str:
    trait, carry = comp["key"]
    return f"{name(trait)} – {name(carry)}"


# ---------------------------------------------------------------- téléchargement

def _get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _cdragon_url(p: str | None) -> str | None:
    if not p:
        return None
    return CDRAGON_GAME + re.sub(r"\.(tex|dds)$", ".png", p.lower())


def _set_number(api: str) -> int:
    m = re.match(r"^TFT(\d+)_", api) or re.match(r"^DA_(\d+)_", api) \
        or re.match(r"^DA_\D+?(\d+)(?:_|$)", api)
    return int(m.group(1)) if m else 0


def entries_from_cdragon(data: dict) -> dict:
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
                        "url": _cdragon_url(c.get("tileIcon") or c.get("squareIcon"))}
        for t in s.get("traits", []):
            if t.get("apiName"):
                idx[t["apiName"]] = {"kind": "trait", "name": t.get("name") or clean(t["apiName"]),
                                     "url": _cdragon_url(t.get("icon"))}
    for it in data.get("items", []):
        api = it.get("apiName")
        if api:
            idx[api] = {"kind": "augment" if it.get("isAugment") else "item",
                        "name": it.get("name") or clean(api), "url": _cdragon_url(it.get("icon"))}
            if it.get("composition") and len(it["composition"]) == 2:
                idx[api]["recipe"] = it["composition"]
    return idx


def entries_from_ddragon(files: dict[str, dict], version: str) -> dict:
    kinds = {"tft-champion": "unit", "tft-trait": "trait", "tft-item": "item",
             "tft-augments": "augment"}
    idx: dict[str, dict] = {}
    for fname, data in files.items():
        for v in (data or {}).get("data", {}).values():
            api = v.get("id")
            if not api:
                continue
            img = v.get("image") or {}
            file = img.get("icon") or img.get("full")
            url = f"{DDRAGON}/cdn/{version}/img/{img.get('group', fname)}/{file}" if file else None
            e = {"kind": kinds[fname], "name": v.get("name") or clean(api), "url": url}
            if fname == "tft-champion":
                e["cost"] = v.get("tier")
            idx[api] = e
    return idx


def build_index(cdragon: dict | None = None, ddragon: dict | None = None,
                ddragon_version: str = "") -> dict:
    """Fusionne les deux sources : Data Dragon (set en cours) l'emporte sur CommunityDragon."""
    idx = entries_from_cdragon(cdragon or {})
    for api, e in entries_from_ddragon(ddragon or {}, ddragon_version).items():
        if "recipe" in idx.get(api, {}):  # Data Dragon n'a pas les recettes : on les garde
            e["recipe"] = idx[api]["recipe"]
        idx[api] = e
    current_items = sorted(v["id"] for v in ((ddragon or {}).get("tft-item") or {})
                           .get("data", {}).values() if v.get("id"))

    # alias : nom sans préfixe -> identifiant du set le plus récent (champions et synergies)
    alias: dict[str, str] = {}
    for api, e in idx.items():
        if e["kind"] not in ("unit", "trait") or not e.get("url"):
            continue
        k = base_key(api)
        if k not in alias or _set_number(api) > _set_number(alias[k]):
            alias[k] = api
    return {"version": INDEX_VERSION, "entries": idx, "alias": alias,
            "current_items": current_items}


def update_index(progress=lambda msg: None) -> None:
    progress("Téléchargement des noms et icônes du jeu (Data Dragon)…")
    dd, version, errors = {}, "", []
    try:
        version = json.loads(_get(f"{DDRAGON}/api/versions.json", 30))[0]
        for f in DDRAGON_FILES:
            dd[f] = json.loads(_get(f"{DDRAGON}/cdn/{version}/data/fr_FR/{f}.json", 60))
    except Exception as e:
        errors.append(f"Data Dragon : {type(e).__name__}")
    progress("Téléchargement des anciens sets (CommunityDragon)…")
    cd = None
    try:
        cd = json.loads(_get(CDRAGON_JSON, timeout=180).decode("utf-8"))
    except Exception as e:
        errors.append(f"CommunityDragon : {type(e).__name__}")
    if not dd and cd is None:
        raise RuntimeError("Noms et icônes indisponibles (" + ", ".join(errors) + ").")
    idx = build_index(cd, dd, version)
    INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    INDEX_FILE.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    reload()


def icon_file(api: str) -> Path:
    """Le nom du fichier dépend de l'adresse de l'image : si la source change
    (nouveau set, meilleure icône), l'ancienne image en cache n'est plus utilisée."""
    i = info(api)
    tag = hashlib.sha1(i["url"].encode()).hexdigest()[:8] if i and i.get("url") else "none"
    return ICON_DIR / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', api)}-{tag}.png"


def missing_icons(apis) -> list[str]:
    out = []
    for api in set(apis):
        i = info(api)
        if i and i.get("url") and not icon_file(api).exists():
            out.append(api)
    return out


def download_icons(apis, progress=lambda done, total: None) -> int:
    todo = missing_icons(apis)
    if not todo:
        return 0
    ICON_DIR.mkdir(parents=True, exist_ok=True)

    def fetch(api):
        try:
            icon_file(api).write_bytes(_get(info(api)["url"], timeout=30))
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
