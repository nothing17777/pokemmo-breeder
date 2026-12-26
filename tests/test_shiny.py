import sys
import unittest
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.planner import DEFAULTS, pair_odds
from app.reference import POWER, STATS, Reference
from app.shiny import averages, pairs, wanted

REF = Reference()


def mon(id, species, gender, ivs, nature="Hardy", **k):
    return dict({"id": id, "species": species, "gender": gender, "ivs": ivs, "nature": nature, "moves": [], "account_id": 1, "ot": None,
                 "shiny": True, "alpha": False, "hidden": False, "keep": False}, **k)


def find(mons, **k):
    return pairs(REF, mons, DEFAULTS, k.pop("own", {}), **k)


class Shiny(unittest.TestCase):
    A = mon(1, "Rapidash", "F", [27, 31, 15, 26, 2, 0], "Lonely")
    B = mon(2, "Donphan", "M", [7, 15, 5, 25, 31, 7], "Jolly")

    def test_averages_match_the_exact_odds(self):
        for i, j in product([None, *range(6)], repeat=2):
            if i is not None and i == j:
                continue
            held = {k: p["ivs"][k] for p, k in ((self.A, i), (self.B, j)) if k is not None}
            item = lambda k: POWER[STATS[k]] if k is not None else None
            exact = [sum(v * p for v, p in d) for d in pair_odds(REF, self.A, self.B, item(i), item(j))["dist"]]
            for x, y in zip(averages(self.A, self.B, held), exact):
                self.assertAlmostEqual(x, y, places=2)

    def test_finds_pairs_and_says_who_is_left(self):
        r = find([self.A, self.B, mon(3, "Seaking", "F", [5] * 6), mon(4, "Donphan", "M", [31] * 6, keep=True), mon(5, "Zapdos", "N", [31] * 6), mon(6, "Tauros", "M", [None] * 6)])
        self.assertEqual([(p["a"], p["b"], p["baby"]) for p in r["pairs"]], [(1, 2, "Ponyta")])
        self.assertEqual((r["alone"], r["left"]), ([3], {"marked keep": 1, "can't breed": 1, "missing IVs": 1}))

    def test_a_shiny_ditto_fits_everyone_but_itself(self):
        r = find([self.B, mon(3, "Ditto", "N", [31] * 6), mon(4, "Ditto", "N", [31] * 6), mon(5, "Seaking", "F", [5] * 6)])
        self.assertEqual(sorted((p["a"], p["b"]) for p in r["pairs"]), [(2, 3), (2, 4), (5, 3), (5, 4)])

    def test_items_go_where_they_help(self):
        r = find([self.A, self.B], want=("atk", "spd"))["pairs"][0]
        self.assertEqual((r["items"], r["average"][1], r["average"][4], r["cost"]), (["Power Bracer", "Power Band"], 31, 31, 20000))
        twins = find([mon(1, "Rapidash", "F", [31] * 6), mon(2, "Rapidash", "M", [31] * 6)])["pairs"][0]
        self.assertEqual((twins["items"], twins["average"]), ([None, None], [31] * 6))

    def test_a_wanted_nature_is_always_passed_or_the_pair_is_dropped(self):
        r = find([self.A, self.B], natures=wanted("Jolly", {}))["pairs"][0]
        self.assertEqual((r["items"][1], r["nature"]), ("Everstone", "Jolly"))
        r = find([self.A, self.B], natures=wanted("Timid", {}))
        self.assertEqual((r["pairs"], r["alone"]), ([], []))
        self.assertRaises(ValueError, wanted, "Sleepy", {})

    def test_ot(self):
        own = {1: "Me"}
        say = lambda a, b, **k: find([dict(self.A, ot=a), dict(self.B, ot=b)], own=own)["pairs"][0]["ot"]
        self.assertEqual([say("Me", "Ann"), say("Ann", "Me"), say("Ann", "Bob"), say("Me", None)], ["keeps", "loses", None, None])
        male = find([dict(self.A, ot="Ann"), mon(2, "Ponyta", "M", [9] * 6, ot="Me")], own=own)["pairs"][0]["ot"]
        self.assertEqual(male, "keeps")        # same family, so his OT stays


if __name__ == "__main__":
    unittest.main()
