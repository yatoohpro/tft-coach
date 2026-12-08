"""
Analyse d'une partie terminée et conseils, en comparant le plateau final
du joueur aux stats méta (comps.json).
"""

import collections

from .assets import comp_title, name
from .stats import carry, comp_key

WEAK_COMP = 4.5      # placement moyen au-dessus duquel une compo est jugée faible
WEAK_AUGMENT = 4.7   # idem pour un augment


def core_ids(comp: dict) -> list[str]:
    return [u["id"] for u in comp.get("core", [])]


def _overlap(comp: dict, units: set[str]) -> float:
    core = core_ids(comp)
    return len(set(core) & units) / len(core) if core else 0.0


def _closest(meta: dict, units: set[str], exclude: list | None = None) -> tuple[dict | None, float]:
    best, score = None, 0.0
    for c in meta.get("comps", []):
        if c["key"] == exclude:
            continue
        o = _overlap(c, units)
        if o > score or (o == score and best and c["avg_place"] < best["avg_place"]):
            best, score = c, o
    return best, score


def _names(ids) -> str:
    return ", ".join(name(i) for i in ids)


def analyse_game(match: dict, puuid: str, meta: dict) -> dict | None:
    """Retourne {placement, comp, board, tips: [(catégorie, texte)], ...} ou None si absent."""
    info = match.get("info", {})
    p = next((x for x in info.get("participants", []) if x.get("puuid") == puuid), None)
    if p is None:
        return None

    place = p["placement"]
    board = p.get("units", [])
    units = {u["character_id"] for u in board}
    by_key = {tuple(c["key"]): c for c in meta.get("comps", [])}
    key = comp_key(p)
    comp = by_key.get(key) if key else None
    tips: list[tuple[str, str]] = []

    # --- choix de compo --------------------------------------------------------
    if comp:
        comp_label = comp_title(comp)
        if comp["avg_place"] > WEAK_COMP:
            alt, o = _closest(meta, units, exclude=comp["key"])
            msg = f"{comp_label} est faible en ce moment ({comp['avg_place']:.2f} de moyenne)."
            if alt and o >= 0.3 and alt["avg_place"] < comp["avg_place"] - 0.3:
                msg += (f" Avec tes champions, {comp_title(alt)} faisait mieux "
                        f"({alt['avg_place']:.2f}).")
            tips.append(("compo", msg))
    else:
        near, o = _closest(meta, units)
        c = carry(board)
        comp_label = f"Hors méta ({name(c['character_id'])})" if c else "Hors méta"
        if near and o >= 0.5:
            comp = near
            comp_label = f"Proche de {comp_title(near)}"
            msg = (f"Ton plateau ressemblait à {comp_title(near)}, mais sans son carry "
                   f"({name(near['carry']['id'])}) ou sa synergie principale. ")
            if near["avg_place"] > WEAK_COMP:
                better, o2 = _closest(meta, units, exclude=near["key"])
                msg += f"De toute façon, cette compo est faible en ce moment ({near['avg_place']:.2f})."
                if better and o2 >= 0.3 and better["avg_place"] < near["avg_place"] - 0.3:
                    msg += (f" Avec tes champions, {comp_title(better)} faisait mieux "
                            f"({better['avg_place']:.2f}).")
            else:
                msg += f"La version complète fait {near['avg_place']:.2f} de moyenne."
            tips.append(("compo", msg))
        elif near and place > 4:
            tips.append(("compo", f"Compo hors méta. La compo méta la plus proche de tes "
                         f"champions était {comp_title(near)} ({near['avg_place']:.2f})."))

    # --- carry : objets et étoiles -------------------------------------------
    c = carry(board)
    if c and comp and c["character_id"] == comp["carry"]["id"]:
        have = c.get("itemNames", [])
        best = comp["carry"]["items"]
        missing = [i for i in best if i not in have]
        if len(missing) >= 2:
            tips.append(("objets", f"Sur {name(c['character_id'])}, les objets les plus joués "
                         f"sont {_names(best)}. Tu avais : {_names(have) or 'rien'}."))
    if c and c.get("tier", 1) < 2 and place > 4 and info.get("game_length", 2000) > 1500:
        tips.append(("étoiles", f"Ton carry {name(c['character_id'])} est resté 1★. "
                     f"Relance (roll) pour le passer 2★ au niveau où il coûte le moins."))

    # --- champions manquants --------------------------------------------------
    if comp and place > 4:
        missing_units = [u for u in core_ids(comp) if u not in units]
        if 1 <= len(missing_units) <= 3:
            tips.append(("champions", f"Il te manquait des champions clés : "
                         f"{_names(missing_units)}."))

    # --- niveau et or ---------------------------------------------------------
    lvl = p.get("level")
    if comp and comp.get("avg_level") and lvl and lvl < comp["avg_level"] - 0.6 and place > 4:
        tips.append(("niveau", f"Tu as fini niveau {lvl}, cette compo finit en moyenne niveau "
                     f"{comp['avg_level']}. Monte de niveau plus tôt."))
    gold = p.get("gold_left", 0)
    if gold >= 15 and place >= 5:
        tips.append(("or", f"Tu as été éliminé avec {gold} or non dépensé. Quand tu perds "
                     f"beaucoup de PV, dépense-le pour monter de niveau ou relancer."))

    # --- augments -------------------------------------------------------------
    aug_stats = meta.get("augments", {})
    weak = [f"{name(a)} ({aug_stats[a]['avg_place']:.2f})"
            for a in p.get("augments", []) or []
            if a in aug_stats and aug_stats[a]["avg_place"] >= WEAK_AUGMENT]
    if weak:
        msg = f"Augments faibles en ce moment : {', '.join(weak)}."
        if comp and comp.get("augments"):
            msg += " Pour cette compo, les meilleurs sont : " + \
                   _names(a["id"] for a in comp["augments"][:3]) + "."
        tips.append(("augments", msg))

    return {
        "match_id": match.get("metadata", {}).get("match_id", "?"),
        "placement": place,
        "comp": comp_label,
        "level": lvl,
        "board": [{"id": u["character_id"], "items": u.get("itemNames", []),
                   "tier": u.get("tier", 1)} for u in board],
        "augments": list(p.get("augments", []) or []),
        "tips": tips,
        "set": info.get("tft_set_number"),
        "datetime": info.get("game_datetime"),
    }


def summarize(games: list[dict]) -> dict:
    n = len(games)
    places = [g["placement"] for g in games]
    cats = collections.Counter(cat for g in games for cat, _ in g["tips"])
    comps = collections.Counter(g["comp"] for g in games)
    return {
        "games": n,
        "avg_place": round(sum(places) / n, 2) if n else 0,
        "top4": round(sum(p <= 4 for p in places) / n * 100) if n else 0,
        "wins": sum(p == 1 for p in places),
        "comps": comps.most_common(3),
        "recurring": cats.most_common(3),
    }


RECURRING_TEXT = {
    "compo": "tu joues souvent des compos faibles ou hors méta",
    "objets": "les objets de ton carry sont souvent loin des meilleurs",
    "étoiles": "ton carry reste souvent 1 étoile",
    "champions": "il te manque souvent des champions clés",
    "niveau": "tu montes de niveau trop tard",
    "or": "tu meurs souvent avec de l'or non dépensé",
    "augments": "tu prends souvent des augments faibles",
}


def spoken_summary(s: dict) -> str:
    if not s["games"]:
        return "Aucune partie à analyser."
    txt = (f"Sur tes {s['games']} dernières parties, tu fais {s['avg_place']:.1f} de placement "
           f"moyen, avec {s['top4']} pour cent de top 4 et {s['wins']} victoires. ")
    rec = [RECURRING_TEXT[c] for c, k in s["recurring"] if k >= 2 and c in RECURRING_TEXT]
    if rec:
        txt += "Points à travailler : " + " ; ".join(rec) + "."
    else:
        txt += "Pas de problème récurrent, continue comme ça."
    return txt


def spoken_game(g: dict) -> str:
    """Résumé vocal d'une seule partie, lu juste après la fin de la partie."""
    p = g["placement"]
    txt = f"Partie terminée : tu finis {'premier' if p == 1 else f'{p}e'}, avec {g['comp']}. "
    if g["tips"]:
        txt += " ".join(t for _cat, t in g["tips"][:2])
    elif p <= 4:
        txt += "Rien à redire, bien joué."
    else:
        txt += "Pas d'erreur évidente sur ton plateau final : regarde ton économie en milieu de partie."
    return txt


def comp_breakdown(games: list[dict]) -> list[dict]:
    """Tes résultats par compo : parties, placement moyen, % de top 4 (les plus jouées d'abord)."""
    by: dict[str, list[int]] = collections.defaultdict(list)
    for g in games:
        by[g["comp"]].append(g["placement"])
    rows = [{"comp": c, "games": len(pl), "avg_place": round(sum(pl) / len(pl), 2),
             "top4": round(sum(x <= 4 for x in pl) / len(pl) * 100)} for c, pl in by.items()]
    rows.sort(key=lambda r: (-r["games"], r["avg_place"]))
    return rows
