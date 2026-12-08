"""Calcul des stats méta à partir des parties de haut niveau."""

import collections
import json
import time
from pathlib import Path

from . import assets, paths
from .assets import clean  # noqa: F401  (réexporté pour compatibilité)
from .riot import RiotClient

RANKED_QUEUE_ID = 1100
MIN_GAMES_PER_COMP = 6
PRIOR_GAMES = 20  # poids du « placement moyen par défaut » (4,5) dans le score de classement
META_VERSION = 3  # à augmenter si le format de comps.json change


def main_trait(traits: list[dict]) -> str | None:
    active = [t for t in traits if t.get("style", 0) > 0 and t.get("tier_current", 0) > 0]
    # les synergies à un seul palier (uniques à un champion) ne définissent pas une compo
    real = [t for t in active if t.get("tier_total", 2) > 1 and "Unique" not in t["name"]]
    active = real or active
    if not active:
        return None
    best = max(active, key=lambda t: (t.get("style", 0), t.get("num_units", 0)))
    return best["name"]


def carry(units: list[dict]) -> dict | None:
    if not units:
        return None
    return max(units, key=lambda u: (len(u.get("itemNames", [])),
                                     u.get("tier", 1), u.get("rarity", 0)))


def comp_key(p: dict) -> tuple[str, str] | None:
    trait = main_trait(p.get("traits", []))
    c = carry(p.get("units", []))
    if not trait or not c or len(c.get("itemNames", [])) < 2:
        return None
    return trait, c["character_id"]


def analyse(matches: list[dict]) -> dict:
    # garder seulement le set le plus récent
    sets = collections.Counter(m["info"].get("tft_set_number") for m in matches)
    current_set = max(s for s in sets if s is not None) if sets else None
    matches = [m for m in matches if m["info"].get("tft_set_number") == current_set]

    groups: dict[tuple, list[dict]] = collections.defaultdict(list)
    all_augs: dict[str, list[int]] = collections.defaultdict(list)
    for m in matches:
        for p in m["info"].get("participants", []):
            for a in p.get("augments", []) or []:
                all_augs[a].append(p["placement"])
            key = comp_key(p)
            if key:
                groups[key].append(p)

    comps = []
    for (trait, carry_id), boards in groups.items():
        n = len(boards)
        if n < MIN_GAMES_PER_COMP:
            continue
        places = [b["placement"] for b in boards]

        unit_count = collections.Counter()
        unit_items: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        for b in boards:
            seen = set()
            for u in b.get("units", []):
                cid = u["character_id"]
                if cid in seen:
                    continue
                seen.add(cid)
                unit_count[cid] += 1
                for it in u.get("itemNames", []):
                    unit_items[cid][it] += 1
        core = [cid for cid, c in unit_count.most_common() if c / n >= 0.5][:9]

        def best_items(cid: str) -> list[str]:
            return [i for i, _ in unit_items[cid].most_common(3)]

        aug_places: dict[str, list[int]] = collections.defaultdict(list)
        for b in boards:
            for a in b.get("augments", []) or []:
                aug_places[a].append(b["placement"])
        augs = [(a, sum(pl) / len(pl), len(pl)) for a, pl in aug_places.items() if len(pl) >= 3]
        augs.sort(key=lambda x: x[1])

        trait_levels = collections.Counter()
        for b in boards:
            for t in b.get("traits", []):
                if t.get("style", 0) > 0:
                    trait_levels[(t["name"], t.get("num_units", 0), t.get("style", 0))] += 1
        traits = []
        for (name, num, style), c in trait_levels.most_common():
            if c / n >= 0.5 and name not in [t["id"] for t in traits]:
                traits.append({"id": name, "num": num, "style": style})
        traits.sort(key=lambda t: (-t["style"], -t["num"]))

        levels = [b["level"] for b in boards if b.get("level")]
        avg_place = sum(places) / n
        score = confidence_score(places)
        comps.append({
            "key": [trait, carry_id],
            "name": f"{clean(trait)} – {clean(carry_id)}",
            "tier": tier_letter(score),
            "score": round(score, 3),
            "games": n,
            "avg_place": round(avg_place, 2),
            "top4": round(sum(p <= 4 for p in places) / n * 100, 1),
            "win": round(sum(p == 1 for p in places) / n * 100, 1),
            "avg_level": round(sum(levels) / len(levels), 1) if levels else None,
            "carry": {"id": carry_id, "items": best_items(carry_id)},
            "core": [{"id": c, "items": best_items(c) if c != carry_id else []} for c in core],
            "traits": traits[:7],
            "augments": [{"id": a, "avg_place": round(avg, 2), "games": g}
                         for a, avg, g in augs[:5]],
        })

    comps.sort(key=lambda c: c["score"])
    return {
        "version": META_VERSION,
        "generated_at": time.strftime("%Y-%m-%d %H:%M"),
        "set": current_set,
        "matches": len(matches),
        "comps": comps,
        "augments": {a: {"avg_place": round(sum(pl) / len(pl), 2), "games": len(pl)}
                     for a, pl in all_augs.items() if len(pl) >= 5},
    }


def confidence_score(places: list[int]) -> float:
    """Placement moyen « prudent » : avec peu de parties, il reste proche de 4,5.
    Ainsi une compo vue 6 fois à 2,3 ne passe pas devant une compo vue 40 fois à 3,6."""
    return (sum(places) + 4.5 * PRIOR_GAMES) / (len(places) + PRIOR_GAMES)


def tier_letter(avg_place: float) -> str:
    if avg_place <= 3.75:
        return "S"
    if avg_place <= 4.1:
        return "A"
    if avg_place <= 4.4:
        return "B"
    return "C"


# ---------------------------------------------------------------- collecte

def load_cached(cache_dir: Path) -> list[dict]:
    out = []
    for f in cache_dir.glob("*.json"):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if m.get("info", {}).get("queue_id") == RANKED_QUEUE_ID:
            out.append(m)
    return out


def apply_trends(meta: dict, previous: dict | None) -> None:
    """Compare chaque compo à la mise à jour précédente du même set.
    trend > 0 : la compo progresse (son score de placement baisse)."""
    if not previous or previous.get("set") != meta.get("set") or not previous.get("comps"):
        return
    before = {tuple(c["key"]): c for c in previous["comps"] if "score" in c}
    meta["previous_update"] = previous.get("generated_at")
    for c in meta["comps"]:
        old = before.get(tuple(c["key"]))
        if old is None:
            c["new"] = True
        else:
            c["trend"] = round(old["score"] - c["score"], 3)


def rebuild_meta(cache_dir: Path = paths.META_CACHE, out_file: Path = paths.META_FILE,
                 ladder: dict | None = None, previous: dict | None = None) -> dict:
    matches = load_cached(cache_dir)
    if not matches:
        raise ValueError("Aucune partie classée téléchargée.")
    result = analyse(matches)
    if ladder:
        result["ladder"] = ladder
    apply_trends(result, previous)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def update_meta(client: RiotClient, platform: str, region: str, players: int,
                max_matches: int, per_player: int = 20, progress=lambda msg, frac: None) -> dict:
    """Télécharge les parties du haut du classement puis recalcule les stats."""
    progress("Récupération du haut du classement…", 0.0)
    puuids, lowest = client.top_players(platform, players)
    if not puuids:
        raise ValueError("Personne n'est encore classé sur ce serveur.")
    ids: list[str] = []
    for i, puuid in enumerate(puuids, 1):
        for mid in client.match_ids(region, puuid, per_player):
            if mid not in ids:
                ids.append(mid)
        progress(f"Liste des parties : {len(ids)} ({i}/{len(puuids)} joueurs)",
                 0.15 * min(len(ids) / max_matches, 1))
        if len(ids) >= max_matches:
            break
    ids = ids[:max_matches]
    for i, mid in enumerate(ids, 1):
        try:
            client.match(region, mid, paths.META_CACHE)
        except Exception:  # une partie qui échoue ne doit pas tout arrêter
            continue
        progress(f"Téléchargement des parties : {i}/{len(ids)}", 0.15 + 0.7 * i / len(ids))
    progress("Calcul des stats…", 0.85)
    try:
        previous = json.loads(paths.META_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        previous = None
    meta = rebuild_meta(ladder={"players": len(puuids), "lowest": lowest}, previous=previous)
    refresh_assets(meta, progress)
    progress("Terminé.", 1.0)
    return meta


def refresh_assets(meta: dict | None, progress=lambda msg, frac: None) -> None:
    """Met à jour les noms français et télécharge les icônes manquantes.
    Une erreur ici ne bloque rien : l'appli affiche alors des noms et icônes de secours."""
    try:
        assets.update_index(lambda msg: progress(msg, 0.87))
        assets.download_icons(assets.meta_ids(meta),
                              lambda d, t: progress(f"Icônes : {d}/{t}", 0.9 + 0.1 * d / t))
    except Exception as e:
        progress(f"Icônes indisponibles ({type(e).__name__}), noms de secours utilisés.", 1.0)


def load_meta(path: Path = paths.META_FILE) -> dict | None:
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    if meta.get("version") != META_VERSION:  # ancien format : on recalcule depuis le cache
        try:
            return rebuild_meta(out_file=path)
        except ValueError:
            return None
    return meta
