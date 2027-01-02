import random
import unittest

from app import overview
from app.planner import STATS, Planner
from app.server import DEFAULTS
from tests.test_planner import REF, SEED, check, mon


def box(n):
    rng = random.Random(SEED)
    names = [s["name"] for s in REF.species.values() if s["breeds"] and s["male"] not in (None,) and s["name"] != "Ditto"][:60]
    out = []
    for i in range(1, n + 1):
        name = "Ditto" if rng.random() < .1 else rng.choice(names)
        male = REF.species[name]["male"]
        out.append(mon(i, name, "N" if male is None else "M" if rng.random() < male else "F",
                       [31 if rng.random() < .3 else rng.randrange(31) for _ in STATS], account_id=1 + i % 2, level=30))
    return out


class Overview(unittest.TestCase):
    def test_every_promise_is_a_legal_plan_within_the_limit(self):
        for r in Planner(REF, box(150), dict(DEFAULTS), None).sweep(31, 5, budget=1.5, seed=2):
            if r["plan"]:
                with self.subTest(r["line"]):
                    self.assertEqual((r["plan"]["breeds"], r["plan"]["buys"], len(r["stats"])), (r["steps"], [], r["count"]))
                    self.assertLessEqual(r["steps"], 5)
                    check(self, r["plan"], {s: 31 for s in r["stats"]})

    def test_roles_give_legal_plans_with_the_right_stats(self):
        rng = random.Random(SEED)
        mons = [dict(m, nature=rng.choice(("Adamant", "Timid", "Jolly", "Modest", "Bold"))) for m in box(150)]
        for role, least in (("Jolly", 31), ("Adamant", 31), ("Timid", 31), ("Modest", 31), ("raid-atk", 30), ("raid-spa", 30)):
            want = overview.ROLES[role]
            for r in Planner(REF, mons, dict(DEFAULTS), None).sweep(least, 5, budget=.7, **want):
                if r["plan"]:
                    with self.subTest(role + " " + r["line"]):
                        self.assertLessEqual(set(want["must"]), set(r["stats"]))
                        self.assertLessEqual(set(r["stats"]), set(want["want"]))
                        self.assertEqual((r["plan"]["breeds"], r["plan"]["buys"], len(r["stats"])), (r["steps"], [], r["count"]))
                        self.assertEqual(bool(want.get("natures")), bool(r["plan"]["nature"]))
                        check(self, r["plan"], {s: least for s in r["stats"]})
                        if want.get("natures"):
                            self.assertIn(r["plan"]["nature"], want["natures"])

    def test_attackers(self):
        side = lambda name, st: REF.attackers(REF.line(name), st)
        self.assertEqual((side("Kirlia", "atk"), side("Kirlia", "spa")), (["Gallade"], ["Gardevoir"]))
        self.assertEqual((side("Marill", "atk"), side("Chansey", "atk"), side("Gible", "spa")), (["Azumarill"], [], []))

    def test_names_the_last_evolution_and_never_the_baby(self):
        rows = Planner(REF, [mon(1, "Snorlax", "F", account_id=1), mon(2, "Chansey", "F", account_id=1), mon(3, "Gible", "F", account_id=1)], dict(DEFAULTS), None).sweep(budget=0)
        self.assertEqual({r["line"]: r["final"] for r in rows}, {"Snorlax": "Snorlax", "Chansey": "Blissey", "Gible": "Garchomp"})

    def test_more_time_never_makes_it_worse(self):
        mons = box(120)
        quick, slow = ({r["line"]: (r["count"], -r["score"]) for r in Planner(REF, mons, dict(DEFAULTS), None).sweep(31, 6, budget=b)} for b in (0, 1.5))
        self.assertTrue(all(slow[k] >= v for k, v in quick.items()))

    def test_parallel_search_is_remembered_and_matches_see_plan(self):
        mons, prices = box(80), dict(DEFAULTS)
        rows = overview.overview(mons, prices, 31, 6, seconds=0.5)
        self.assertIs(overview.overview(mons, prices, 31, 6), rows)
        r = next(r for r in rows if r["plan"])
        self.assertLessEqual(overview.promised(mons, prices, r["line"], {s: 31 for s in r["stats"]})["cost"], r["plan"]["cost"])
        self.assertIsNone(overview.promised(mons[1:], prices, r["line"], {s: 31 for s in r["stats"]}))


if __name__ == "__main__":
    unittest.main()
