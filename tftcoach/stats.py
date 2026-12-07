"""Calcul des stats méta à partir des parties de haut niveau."""

import collections
import json
import time
from pathlib import Path

from . import paths
from .riot import RiotClient

RANKED_QUEUE_ID = 1100
MIN_GAMES_PER_COMP = 8


def clean(name: str) -> str:
    """'TFT14_Jinx' -> 'Jinx', 'TFT_Item_InfinityEdge' -> 'InfinityEdge'."""
    for prefix in ("TFT_Item_", "TFT_Augment_"):
        if name.startswith(prefix):
            return name[len(prefix):]
    if name.startswith("TFT") and "_" in name:
        rest = name.split("_", 1)[1]
        for prefix in ("Item_", "Augment_"):
            if rest.startswith(prefix):
                rest = rest[len(prefix):]
        return rest
    return name


def main_trait(traits: list[dict]) -> str | None:
    active = [t for t in traits if t.get("style", 0) > 0 and t.get("tier_current", 0) > 0]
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
            return [clean(i) for i, _ in unit_items[cid].most_common(3)]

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
                    trait_levels[(t["name"], t.get("num_units", 0))] += 1
        traits = []
        for (name, num), c in trait_levels.most_common():
            if c / n >= 0.5 and name not in [t[0] for t in traits]:
                traits.append((name, num))

        levels = [b["level"] for b in boards if b.get("level")]
        comps.append({
            "key": [trait, carry_id],
            "core_ids": core,
            "avg_level": round(sum(levels) / len(levels), 1) if levels else None,
            "name": f"{clean(trait)} – {clean(carry_id)}",
            "games": n,
            "avg_place": round(sum(places) / n, 2),
            "top4": round(sum(p <= 4 for p in places) / n * 100, 1),
            "win": round(sum(p == 1 for p in places) / n * 100, 1),
            "carry": {"unit": clean(carry_id), "items": best_items(carry_id)},
            "core_units": [{"unit": clean(c), "items": best_items(c) if c != carry_id else []}
                           for c in core],
            "traits": [f"{num} {clean(name)}" for name, num in traits[:6]],
            "augments": [{"name": clean(a), "avg_place": round(avg, 2), "games": g}
                         for a, avg, g in augs[:5]],
        })

    comps.sort(key=lambda c: c["avg_place"])
    return {
        "generated_at": time.strftime("%Y-%m-%d %H:%M"),
        "set": current_set,
        "matches": len(matches),
        "comps": comps,
        "augments": {clean(a): {"avg_place": round(sum(pl) / len(pl), 2), "games": len(pl)}
                     for a, pl in all_augs.items() if len(pl) >= 5},
    }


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


def rebuild_meta(cache_dir: Path = paths.META_CACHE, out_file: Path = paths.META_FILE) -> dict:
    matches = load_cached(cache_dir)
    if not matches:
        raise ValueError("Aucune partie classée téléchargée.")
    result = analyse(matches)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def update_meta(client: RiotClient, platform: str, region: str, players: int,
                max_matches: int, per_player: int = 10, progress=lambda msg, frac: None) -> dict:
    """Télécharge les parties du haut du classement puis recalcule les stats."""
    progress("Récupération du haut du classement…", 0.0)
    puuids = client.top_players(platform, players)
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
        progress(f"Téléchargement des parties : {i}/{len(ids)}", 0.15 + 0.85 * i / len(ids))
    progress("Calcul des stats…", 1.0)
    return rebuild_meta()


def load_meta(path: Path = paths.META_FILE) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None
