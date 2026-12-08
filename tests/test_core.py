import unittest

from tftcoach import advice, assets, stats, updater
from tests.fake_data import make_matches


class StatsTest(unittest.TestCase):
    def setUp(self):
        self.matches = make_matches()
        self.meta = stats.analyse(self.matches)

    def test_clean_names(self):
        self.assertEqual(stats.clean("TFT16_Jinx"), "Jinx")
        self.assertEqual(stats.clean("TFT_Item_InfinityEdge"), "Infinity Edge")
        self.assertEqual(stats.clean("TFT9_Augment_Foo"), "Foo")
        self.assertEqual(stats.clean("DA_Nasus19"), "Nasus")
        self.assertEqual(stats.clean("DA_Bodyguard19_Emblem"), "Bodyguard Emblem")
        self.assertEqual(assets.base_key("DA_Nasus19"), assets.base_key("TFT17_Nasus"))

    def test_comps_found_and_sorted(self):
        names = [c["name"] for c in self.meta["comps"]]
        self.assertEqual(len(names), 3)
        self.assertEqual(names[0], "Sniper – Jinx")  # la compo la plus forte est en tête
        scores = [c["score"] for c in self.meta["comps"]]
        self.assertEqual(scores, sorted(scores))

    def test_small_samples_are_not_overrated(self):
        lucky = stats.confidence_score([2] * 6)          # 6 parties à 2,0
        solid = stats.confidence_score([3, 4] * 20)      # 40 parties à 3,5
        self.assertLess(solid, lucky)

    def test_comp_details(self):
        jinx = self.meta["comps"][0]
        self.assertEqual(jinx["carry"]["id"], "TFT16_Jinx")
        self.assertEqual(len(jinx["carry"]["items"]), 3)
        self.assertIn("TFT16_Vi", advice.core_ids(jinx))
        self.assertEqual(jinx["tier"], "S")
        self.assertIn("TFT_Augment_Ascension", self.meta["augments"])

    def test_old_set_ignored(self):
        old = make_matches(10, seed=2)
        for m in old:
            m["info"]["tft_set_number"] = 15
        meta = stats.analyse(self.matches + old)
        self.assertEqual(meta["set"], 16)
        self.assertEqual(meta["matches"], len(self.matches))


class AssetsTest(unittest.TestCase):
    def test_build_index(self):
        data = {
            "sets": {"16": {"champions": [
                {"apiName": "TFT16_Jinx", "name": "Jinx", "cost": 4, "traits": ["Sniper"],
                 "tileIcon": "ASSETS/Characters/TFT16_Jinx/HUD/TFT16_Jinx_Square.tex"},
                {"apiName": "TFT16_Jinx", "name": "Jinx (tuto)", "cost": 1, "traits": []}],
                "traits": [{"apiName": "TFT16_Sniper", "name": "Tireur d'élite",
                            "icon": "assets/ux/traiticons/sniper.tex"}]}},
            "setData": [],
            "items": [{"apiName": "TFT_Item_InfinityEdge", "name": "Lame d'infini",
                       "icon": "assets/items/ie.tex", "isAugment": False},
                      {"apiName": "TFT_Augment_Ascension", "name": "Ascension",
                       "icon": "assets/augments/asc.tex", "isAugment": True}],
        }
        built = assets.build_index(cdragon=data)
        idx = built["entries"]
        self.assertEqual(built["alias"]["jinx"], "TFT16_Jinx")
        self.assertEqual(idx["TFT16_Jinx"]["name"], "Jinx")  # la version jouable est gardée
        self.assertEqual(idx["TFT16_Jinx"]["url"], assets.CDRAGON_GAME +
                         "assets/characters/tft16_jinx/hud/tft16_jinx_square.png")
        self.assertEqual(idx["TFT_Item_InfinityEdge"]["kind"], "item")
        self.assertEqual(idx["TFT_Augment_Ascension"]["kind"], "augment")
        self.assertEqual(idx["TFT16_Sniper"]["name"], "Tireur d'élite")

    def test_ddragon_wins_for_current_set(self):
        cd = {"sets": {"17": {"champions": [{"apiName": "TFT17_Ahri", "name": "Ahri (ancien)",
                                             "cost": 2, "traits": ["X"],
                                             "tileIcon": "assets/old_ahri.tex"}],
                              "traits": []}}, "items": []}
        dd = {"tft-champion": {"data": {"x": {"id": "DA_19_Ahri", "name": "Ahri", "tier": 4,
                                              "image": {"full": "DA_19_Ahri_Splash.png",
                                                        "icon": "DA_19_Ahri.png",
                                                        "group": "tft-champion"}}}}}
        built = assets.build_index(cdragon=cd, ddragon=dd, ddragon_version="16.23.1")
        e = built["entries"]["DA_19_Ahri"]
        self.assertEqual(e["cost"], 4)
        self.assertEqual(e["url"], "https://ddragon.leagueoflegends.com/cdn/16.23.1/img/"
                                   "tft-champion/DA_19_Ahri.png")
        self.assertEqual(built["alias"]["ahri"], "DA_19_Ahri")  # le set 19 passe avant le 17

    def test_fallback_names(self):
        self.assertEqual(assets.name("TFT16_Inconnu"), "Inconnu")
        self.assertEqual(assets.comp_title({"key": ["TFT16_Sniper", "TFT16_Jinx"]}),
                         "Sniper – Jinx")


class TrendTest(unittest.TestCase):
    def test_trends(self):
        meta = stats.analyse(make_matches())
        prev = {"set": meta["set"], "generated_at": "hier",
                "comps": [dict(c, score=c["score"] + 0.5) for c in meta["comps"][1:]]}
        stats.apply_trends(meta, prev)
        self.assertTrue(meta["comps"][0].get("new"))
        self.assertAlmostEqual(meta["comps"][1]["trend"], 0.5, places=3)
        self.assertEqual(meta["previous_update"], "hier")

    def test_no_trend_across_sets(self):
        meta = stats.analyse(make_matches())
        stats.apply_trends(meta, {"set": 3, "comps": meta["comps"]})
        self.assertNotIn("trend", meta["comps"][0])


class GameWatchTest(unittest.TestCase):
    def test_start_and_end(self):
        from tftcoach.gamewatch import GameWatcher
        events, now = [], [100.0]
        w = GameWatcher(lambda: events.append("start"), lambda d: events.append(("end", d)),
                        clock=lambda: now[0])
        w.poll(False)
        w.poll(True)
        w.poll(True)
        now[0] = 1900.0
        w.poll(False)
        self.assertEqual(events, ["start", ("end", 1800.0)])


class UpdaterTest(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(updater.parse_version("v0.10.2"), (0, 10, 2))
        self.assertTrue(updater.is_newer("v0.10.0", "0.9.9"))
        self.assertTrue(updater.is_newer("0.3.0", "0.2.0"))
        self.assertFalse(updater.is_newer("v0.2.0", "0.2.0"))
        self.assertFalse(updater.is_newer("0.1.9", "0.2.0"))

    def test_not_frozen_in_tests(self):
        self.assertFalse(updater.can_self_update())


class AdviceTest(unittest.TestCase):
    def setUp(self):
        self.matches = make_matches()
        self.meta = stats.analyse(self.matches)

    def test_every_game_analysed(self):
        games = [advice.analyse_game(m, "p3", self.meta) for m in self.matches[:10]]
        self.assertTrue(all(g is not None for g in games))
        s = advice.summarize(games)
        self.assertEqual(s["games"], 10)
        self.assertIn("parties", advice.spoken_summary(s))
        self.assertTrue(games[0]["board"])
        self.assertIn("Partie terminée", advice.spoken_game(games[0]))
        rows = advice.comp_breakdown(games)
        self.assertEqual(sum(r["games"] for r in rows), 10)

    def test_unknown_player(self):
        self.assertIsNone(advice.analyse_game(self.matches[0], "inconnu", self.meta))

    def test_weak_comp_flagged(self):
        weak = next(c for c in self.meta["comps"] if c["avg_place"] > advice.WEAK_COMP)
        for m in self.matches:
            for p in m["info"]["participants"]:
                if stats.comp_key(p) == tuple(weak["key"]):
                    g = advice.analyse_game(m, p["puuid"], self.meta)
                    self.assertIn("compo", [cat for cat, _ in g["tips"]])
                    return
        self.fail("aucune partie avec la compo faible")

    def test_empty_summary(self):
        self.assertEqual(advice.spoken_summary(advice.summarize([])), "Aucune partie à analyser.")


if __name__ == "__main__":
    unittest.main()
