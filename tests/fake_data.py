"""Génère des parties TFT factices, au format de l'API Riot, pour les tests."""

import random

COMPS = [
    ("TFT16_Sniper", "TFT16_Jinx", ["TFT16_Jinx", "TFT16_Vi", "TFT16_Caitlyn", "TFT16_Ashe",
                                    "TFT16_Leona", "TFT16_Braum", "TFT16_Ezreal"], 3.6),
    ("TFT16_Arcanist", "TFT16_Ahri", ["TFT16_Ahri", "TFT16_Lux", "TFT16_Syndra", "TFT16_Sett",
                                      "TFT16_Galio", "TFT16_Karma"], 4.2),
    ("TFT16_Bruiser", "TFT16_Darius", ["TFT16_Darius", "TFT16_Garen", "TFT16_Sion", "TFT16_Vi",
                                       "TFT16_Nami", "TFT16_Shen"], 4.9),
]
AUGS = ["TFT_Augment_JeweledLotus", "TFT_Augment_CyberneticImplants",
        "TFT_Augment_Ascension", "TFT_Augment_PortableForge"]
ITEMS = ["TFT_Item_InfinityEdge", "TFT_Item_GuinsoosRageblade", "TFT_Item_LastWhisper",
         "TFT_Item_JeweledGauntlet", "TFT_Item_BlueBuff", "TFT_Item_Bloodthirster"]


def make_matches(n: int = 120, seed: int = 1) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for m in range(n):
        parts = []
        for slot in range(8):
            trait, carry, units, base = rng.choice(COMPS)
            place = max(1, min(8, round(rng.gauss(base, 2))))
            parts.append({
                "puuid": f"p{slot}",
                "placement": place,
                "level": rng.choice([7, 8, 8, 9]),
                "gold_left": rng.choice([0, 3, 25]),
                "traits": [{"name": trait, "num_units": 4, "style": 3, "tier_current": 2}],
                "units": [{"character_id": u, "tier": rng.choice([1, 2, 2]), "rarity": 3,
                           "itemNames": rng.sample(ITEMS, 3) if u == carry else []}
                          for u in units],
                "augments": rng.sample(AUGS, 3),
            })
        out.append({"metadata": {"match_id": f"EUW1_{m}"},
                    "info": {"queue_id": 1100, "tft_set_number": 16, "game_length": 2100,
                             "participants": parts}})
    return out
