"""
Analyse d'une partie terminée et conseils, en comparant le plateau final
du joueur aux stats méta de data/comps.json.
"""

import collections

from .stats import carry, clean, comp_key

WEAK_COMP = 4.5      # placement moyen au-dessus duquel une compo est jugée faible
WEAK_AUGMENT = 4.7   # idem pour un augment


def _overlap(comp: dict, units: set[str]) -> float:
    core = comp.get("core_ids") or []
    return len(set(core) & units) / len(core) if core else 0.0


def _closest(meta: dict, units: set[str], exclude: str | None = None) -> tuple[dict | None, float]:
    best, score = None, 0.0
    for c in meta.get("comps", []):
        if c["name"] == exclude:
            continue
        o = _overlap(c, units)
        if o > score or (o == score and best and c["avg_place"] < best["avg_place"]):
            best, score = c, o
    return best, score


def analyse_game(match: dict, puuid: str, meta: dict) -> dict | None:
    """Retourne {placement, comp, tips: [(catégorie, texte)], ...} ou None si absent."""
    info = match.get("info", {})
    p = next((x for x in info.get("participants", []) if x.get("puuid") == puuid), None)
    if p is None:
        return None

    place = p["placement"]
    units = {u["character_id"] for u in p.get("units", [])}
    by_key = {tuple(c["key"]): c for c in meta.get("comps", []) if c.get("key")}
    key = comp_key(p)
    comp = by_key.get(key) if key else None
    tips: list[tuple[str, str]] = []

    # --- choix de compo --------------------------------------------------------
    if comp:
        comp_label = comp["name"]
        if comp["avg_place"] > WEAK_COMP:
            alt, o = _closest(meta, units, exclude=comp["name"])
            if alt and o >= 0.3 and alt["avg_place"] < comp["avg_place"] - 0.3:
                tips.append(("compo", f"{comp['name']} est faible en ce moment "
                             f"({comp['avg_place']:.2f} de moyenne). Avec tes champions, "
                             f"{alt['name']} faisait mieux ({alt['avg_place']:.2f})."))
            else:
                tips.append(("compo", f"{comp['name']} est faible en ce moment "
                             f"({comp['avg_place']:.2f} de moyenne)."))
    else:
        near, o = _closest(meta, units)
        c = carry(p.get("units", []))
        comp_label = f"hors méta ({clean(c['character_id'])})" if c else "hors méta"
        if near and o >= 0.5:
            comp = near
            comp_label = f"proche de {near['name']}"
            tips.append(("compo", f"Ton plateau ressemblait à {near['name']}, mais sans "
                         f"son carry ({near['carry']['unit']}) ou sa synergie principale. "
                         f"La version complète fait {near['avg_place']:.2f} de moyenne."))
        elif near and place > 4:
            tips.append(("compo", f"Compo hors méta. La compo méta la plus proche de tes "
                         f"champions était {near['name']} ({near['avg_place']:.2f})."))

    # --- carry : objets et étoiles -------------------------------------------
    c = carry(p.get("units", []))
    if c and comp and clean(c["character_id"]) == comp["carry"]["unit"]:
        have = [clean(i) for i in c.get("itemNames", [])]
        best = comp["carry"]["items"]
        missing = [i for i in best if i not in have]
        if len(missing) >= 2:
            tips.append(("objets", f"Sur {comp['carry']['unit']}, les objets les plus joués sont "
                         f"{', '.join(best)}. Tu avais : {', '.join(have) or 'rien'}."))
    if c and c.get("tier", 1) < 2 and place > 4 and info.get("game_length", 2000) > 1500:
        tips.append(("étoiles", f"Ton carry {clean(c['character_id'])} est resté 1★. "
                     f"Relance (roll) pour le passer 2★ au niveau où il coûte le moins."))

    # --- champions manquants --------------------------------------------------
    if comp and place > 4:
        missing_units = [clean(u) for u in comp.get("core_ids", []) if u not in units]
        if 1 <= len(missing_units) <= 3:
            tips.append(("champions", f"Il te manquait des champions clés : "
                         f"{', '.join(missing_units)}."))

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
    weak = []
    for a in p.get("augments", []) or []:
        s = aug_stats.get(clean(a))
        if s and s["avg_place"] >= WEAK_AUGMENT:
            weak.append(f"{clean(a)} ({s['avg_place']:.2f})")
    if weak:
        msg = f"Augments faibles en ce moment : {', '.join(weak)}."
        if comp and comp.get("augments"):
            msg += " Pour cette compo, les meilleurs sont : " + \
                   ", ".join(a["name"] for a in comp["augments"][:3]) + "."
        tips.append(("augments", msg))

    return {
        "match_id": match.get("metadata", {}).get("match_id", "?"),
        "placement": place,
        "comp": comp_label,
        "level": lvl,
        "augments": [clean(a) for a in p.get("augments", []) or []],
        "tips": tips,
        "set": info.get("tft_set_number"),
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
