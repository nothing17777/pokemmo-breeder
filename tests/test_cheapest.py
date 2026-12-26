import unittest
from itertools import product

from app.planner import Planner
from app.reference import Reference

REF = Reference()
Z = ("hp", "atk", "def", "spa", "spd", "spe")


def mon(id, species, gender, good, nature="Hardy", level=1):
    return {"id": id, "species": species, "gender": gender, "nature": nature, "level": level, "moves": [], "account_id": 1,
            "ivs": [31 if s in good else 0 for s in Z]}


class Cheapest(unittest.TestCase):
    def test_contested_parents_are_shared_out_at_the_lowest_cost(self):
        own = [mon(1, "Gible", "F", ["atk"]), mon(2, "Gible", "M", ["spe"]), mon(3, "Gible", "F", ["hp"]), mon(4, "Gible", "M", ["atk", "hp"]),
               mon(5, "Dratini", "M", ["atk", "spe"], level=100), mon(6, "Ditto", None, ["hp", "spe"])]
        r = Planner(REF, own).plan("Gible", {"hp": 31, "atk": 31, "spe": 31})
        self.assertFalse(r["buys"])
        self.assertEqual(len(r["uses"]), len(set(r["uses"])))
        self.assertLessEqual(r["breeds"], 3)
        self.assertEqual(r["gap"], 0)

    def test_the_floor_is_never_above_a_real_plan(self):
        for n, (a, b) in enumerate(product(("atk", "spa", "hp"), repeat=2)):
            own = [mon(1, "Gible", "F", [a]), mon(2, "Gible", "M", [b]), mon(3, "Gible", "F", ["spe"]), mon(4, "Bagon", "M", ["spe", a]), mon(5, "Ditto", None, [b])]
            p = Planner(REF, own)
            r = p.plan("Gible", {s: 31 for s in {a, b, "spe"}})
            if not r["buys"]:
                self.assertGreaterEqual(r["gap"], 0)
                self.assertLessEqual(p.floor, r["cost"] + 1000 * r["breeds"] + sum(p.worth[i] for i in r["uses"]) + 1)


if __name__ == "__main__":
    unittest.main()
