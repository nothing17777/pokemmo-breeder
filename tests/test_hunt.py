import random
import sys
import unittest
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.hunt import hunt
from app.planner import can_pair
from app.reference import Reference

REF = Reference()


def mons(*groups):
    out = []
    for species, gender, n in groups:
        out += [{"id": len(out) + i, "species": species, "gender": gender, "ivs": [1, 2, 3, 4, 5, 6], "nature": "Hardy", "evs": None, "shiny": False,
                 "alpha": False, "hidden": False, "keep": False, "account_id": 1, "ot": None} for i in range(n)]
    return out


def most(f, m, d, o):
    """The most eggs there can be, by trying everything. Any gender of baby can be chosen."""
    seen = {}

    def go(f, m, d, o):
        k = (f, m, d, o)
        if k not in seen:
            after = [(f - 1, m, d - 1, o)] * (f and d > 0) + [(f, m - 1, d - 1, o)] * (m and d > 0) + [(f - 1, m, d, o - 1)] * (f and o > 0) + [(f - 1, m - 1, d, o)] * (f and m > 0)
            seen[k] = max((1 + max(go(a + 1, b, c, e), go(a, b + 1, c, e)) for a, b, c, e in after), default=0)
        return seen[k]
    return go(f, m, d, o)


def at_once(f, m, d, o):
    return max(y + a + min(f - y - a + m - y, d) for y in range(min(f, m) + 1) for a in range(min(f - y, o) + 1))


class Hunt(unittest.TestCase):
    def test_counts_match_trying_everything(self):
        for f, m, d, o in product(range(4), repeat=4):
            all_ = mons(("Charmander", "F", f), ("Charmeleon", "M", m), ("Ditto", "N", d), ("Dratini", "M", o))
            r = hunt(REF, "Charizard", all_)
            self.assertEqual((r["baby"], r["most"], len(r["first"])), ("Charmander", most(f, m, d, o), at_once(f, m, d, o)), (f, m, d, o))
            ids = [i for p in r["first"] for i in p]
            self.assertEqual(len(ids), len(set(ids)))
            for a, b in r["first"]:
                problem, main, _ = can_pair(REF, all_[a], all_[b])
                self.assertIsNone(problem)
                self.assertEqual(REF.line(main["species"]), 4)

    def test_other_kinds_of_family(self):
        def eggs(name, *g):
            r = hunt(REF, name, mons(*g))
            return r["most"], len(r["first"]), r["why_not"]
        self.assertEqual(eggs("Beldum", ("Beldum", "N", 3), ("Ditto", "N", 1)), (3, 2, None))              # genderless
        self.assertEqual(eggs("Tauros", ("Tauros", "M", 2), ("Ditto", "N", 5), ("Miltank", "F", 3)), (5, 2, None))     # only males
        self.assertEqual(eggs("Miltank", ("Miltank", "F", 2), ("Tauros", "M", 5)), (5, 2, None))           # only females
        self.assertEqual(eggs("Pikachu", ("Pikachu", "F", 1), ("Ditto", "N", 5)), (1, 1, "evolve"))        # hatches as a Pichu
        self.assertEqual(eggs("Nidoran♀", ("Nidoran♀", "F", 1), ("Ditto", "N", 5)), (5, 1, None))                  # gives Nidoran♂ too
        self.assertRaises(ValueError, hunt, REF, "Mewtwo", [])

    def test_expected_eggs_match_playing_it_out(self):
        rnd, total, runs = random.Random(3), 0, 3000
        for _ in range(runs):                    # 1 female, 40 Ditto, 30 males; seven in eight babies are male
            female, ditto, males = True, 40, 30
            while ditto or female and males:
                if female and males:
                    males -= 1
                else:
                    ditto -= 1
                total, female = total + 1, rnd.random() < .125
        r = hunt(REF, "Charmander", mons(("Charmander", "F", 1), ("Ditto", "N", 40), ("Dratini", "M", 30)))
        self.assertAlmostEqual(r["eggs"], total / runs, delta=2)
        self.assertEqual(r["most"], 70)

    def test_few_females_and_no_ditto(self):
        for girls, boys, low, high in ((1, 30, 1, 1.4), (2, 50, 2, 3), (10, 10, 10, 13)):
            eggs = hunt(REF, "Charmander", mons(("Charmander", "F", girls), ("Charmander", "M", boys)))["eggs"]
            self.assertTrue(low <= eggs <= high, (girls, boys, eggs))

    def test_family_pairs_use_the_worst_first(self):
        l = mons(("Pidgey", "F", 1), ("Pidgey", "M", 2)); l[1]["ivs"], l[2]["ivs"] = [31] * 6, [1] * 6
        self.assertEqual(hunt(REF, "Pidgey", l)["first"], [[l[0]["id"], l[2]["id"]]])

    def test_starts_with_the_players_own_ot(self):
        a, b, d = mons(("Charmander", "M", 2), ("Ditto", "N", 1))
        b["ot"], b["ivs"] = "Me", [31] * 6
        self.assertEqual(hunt(REF, "Charmander", [a, b, d], {1: "Me"})["first"], [[b["id"], d["id"]]])

    def test_leaves_out_what_the_player_would_miss(self):
        a, b, c, d, e = mons(("Charmander", "F", 5))
        a["shiny"], b["keep"], c["alpha"], d["ivs"], e["evs"] = True, True, True, [15] * 6, [252, 252, 6, 0, 0, 0]
        r = hunt(REF, "Charmander", [a, b, c, d, e] + mons(("Ditto", "N", 1)))
        self.assertEqual((r["first"], r["left"]), ([], {"shiny": 1, "marked keep": 1, "Alphas": 1, "starters or gifts": 1, "EV trained": 1}))


if __name__ == "__main__":
    unittest.main()
