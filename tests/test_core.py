import unittest

from tftcoach import advice, stats
from tests.fake_data import make_matches


class StatsTest(unittest.TestCase):
    def setUp(self):
        self.matches = make_matches()
        self.meta = stats.analyse(self.matches)

    def test_clean_names(self):
        self.assertEqual(stats.clean("TFT16_Jinx"), "Jinx")
        self.assertEqual(stats.clean("TFT_Item_InfinityEdge"), "InfinityEdge")
        self.assertEqual(stats.clean("TFT9_Augment_Foo"), "Foo")

    def test_comps_found_and_sorted(self):
        names = [c["name"] for c in self.meta["comps"]]
        self.assertEqual(len(names), 3)
        self.assertEqual(names[0], "Sniper – Jinx")  # la compo la plus forte est en tête
        places = [c["avg_place"] for c in self.meta["comps"]]
        self.assertEqual(places, sorted(places))

    def test_comp_details(self):
        jinx = self.meta["comps"][0]
        self.assertEqual(jinx["carry"]["unit"], "Jinx")
        self.assertEqual(len(jinx["carry"]["items"]), 3)
        self.assertIn("TFT16_Vi", jinx["core_ids"])
        self.assertTrue(self.meta["augments"])

    def test_old_set_ignored(self):
        old = make_matches(10, seed=2)
        for m in old:
            m["info"]["tft_set_number"] = 15
        meta = stats.analyse(self.matches + old)
        self.assertEqual(meta["set"], 16)
        self.assertEqual(meta["matches"], len(self.matches))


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
