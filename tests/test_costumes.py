"""Event costumes: read from the export, never bred away by accident, and kept by the plans that ask for it."""
import json
import os
import random
import tempfile
import unittest
import zipfile
from pathlib import Path

from app import export, hunt, server, shiny, sync
from app.planner import DEFAULTS, Planner, PlanError, can_pair, pair_odds
from app.reference import STATS, Reference
from app.store import Store
from tests.test_planner import check, mon

REF = Reference()
SEED = int(os.environ.get("SEED", 3))


def costumes(case, plan, mons):
    """Replay the costumes by the game's rules: one parent at most wears one, and the baby has to be its family."""
    by = {m["id"]: m for m in mons}

    def walk(n):
        if n["how"] == "own":
            case.assertEqual(n["costume"], bool(by[n["id"]].get("costume")))
            return n["costume"], REF.line(n["species"])
        if n["how"] == "buy":
            return n["costume"], n["line"]
        a, b = walk(n["main"]), walk(n["partner"])
        case.assertFalse(a[0] and b[0], "two with costumes")
        for worn, line in (a, b):
            case.assertTrue(not worn or line == n["line"], "the baby can't get that costume")
        case.assertEqual(n["costume"], a[0] or b[0])
        return n["costume"], n["line"]
    return walk(plan["tree"])[0]


def row(uid, species, number, form=0, **k):
    return dict({"object_id": uid, "species_id": number, "form_id": form, "species_name": species, "gender": 0, "level": 50, "nature_name": "Jolly", "nature_string_id": 180013, "ability_name": "Rough Skin",
                 "ability_id": 24, "hidden_ability": True, "ivs": "31/31/31/0/31/31", "evs": "0/0/0/0/0/0", "ot": "Ann", "alpha": False, "shiny": False, "moves": [{"move_id": 337, "move_name": "Dragon Claw"}]}, **k)


class Costumes(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def read(self, *rows):
        path = Path(self.dir.name) / "dump.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("data/monsters.json", json.dumps({"pc": list(rows)}))
        return export.read(path, REF)["found"]

    def test_only_a_costume_counts_as_one(self):
        # Deerling's seasons and Rotom's shapes use the same number.
        found = self.read(row("1", "Garchomp", 445, 1), row("2", "Garchomp", 445), row("3", "Deerling", 585, 1), row("4", "Rotom", 479, 1))
        self.assertEqual([d["costume"] for d in found], [True, False, False, False])

    def test_text_mods_change_nothing(self):
        """Mods like SupersStrings rewrite what things are called, natures above all."""
        plain = row("1", "Garchomp", 445, 1)
        odd = json.loads(json.dumps(plain), object_hook=lambda d: {k: "\u200b[X] ???" if k.endswith("_name") else v for k, v in d.items()})
        self.assertEqual(self.read(plain), self.read(odd))
        self.assertEqual(self.read(row("1", "Garchomp", 445, nature_name="Jolly [+Spe|-SpA]", nature_string_id=None))[0]["nature"], "Jolly")

    def test_an_older_list_learns_about_costumes_from_the_next_export(self):
        s = Store(Path(self.dir.name) / "l.db", REF)
        a = s.save_account("A")
        found = self.read(row("1", "Garchomp", 445, 1), row("2", "Garchomp", 445))
        s.save_export(a, [{k: v for k, v in d.items() if k != "costume"} for d in found], "Ann")
        s.run(lambda c: c.execute("ALTER TABLE pokemon DROP COLUMN costume"))
        s = Store(s.path, REF)
        self.assertEqual([p["costume"] for p in s.pokemon()], [False, False])
        changed = sync.compare(REF, a, found, [], s.accounts(), s.pokemon())[0]
        self.assertEqual([d["costume"] for d in changed.values()], [True])        # only the one that wears it
        s.save_export(a, [dict(d, id=p["id"]) for d, p in zip(found, s.pokemon())])
        self.assertEqual([p["costume"] for p in s.pokemon()], [True, False])
        i = s.save_pokemon({"account_id": a, "species": "Ditto", "ivs": [1] * 6, "costume": True})
        self.assertFalse(next(p for p in s.pokemon() if p["id"] == i)["costume"])        # Ditto has none

    def test_pairs(self):
        m = lambda i, s, g, c=False, **k: mon(i, s, g, costume=c, **k)
        why = lambda a, b: can_pair(REF, a, b)[0]
        self.assertIn("costumes", why(m(1, "Garchomp", "F", True), m(2, "Garchomp", "M", True)))
        self.assertIn("costumes", why(m(1, "Garchomp", "F", True), m(2, "Charizard", "M", True)))
        self.assertIn("Gible", why(m(1, "Dragonite", "F"), m(2, "Garchomp", "M", True)))         # a father of another family
        for a, b in ((m(1, "Garchomp", "F", True), m(2, "Dragonite", "M")), (m(1, "Gible", "F"), m(2, "Garchomp", "M", True)), (m(1, "Garchomp", "M", True), m(2, "Ditto", None))):
            self.assertIsNone(why(a, b))
            self.assertTrue(pair_odds(REF, a, b)["costume"])
        self.assertFalse(pair_odds(REF, m(1, "Gible", "F"), m(2, "Garchomp", "M"))["costume"])
        good = [31] * 6
        r = shiny.pairs(REF, [m(1, "Garchomp", "F", True, ivs=good, shiny=True, nature="Jolly", account_id=1), m(2, "Dragonite", "M", ivs=good, shiny=True, nature="Jolly", account_id=1),
                              m(3, "Gible", "M", True, ivs=good, shiny=True, nature="Jolly", account_id=1)], DEFAULTS, {})
        self.assertEqual([(p["a"], p["b"], p["costume"]) for p in r["pairs"]], [(1, 2, True)])

    def test_plans_leave_costumes_alone_unless_asked(self):
        mons = [mon(1, "Garchomp", "F", (31, 31, 0, 0, 0, 0), costume=True), mon(2, "Gible", "M", (0, 0, 0, 0, 0, 31)), mon(3, "Gible", "F", (31, 0, 0, 0, 0, 0))]
        p = Planner(REF, mons).plan("Gible", {"hp": 31, "spe": 31})
        self.assertEqual((sorted(p["uses"]), p["buys"], p["skipped"], p["costume"]), ([2, 3], [], {"with a costume": 1}, False))
        planner = Planner(REF, mons)
        for _ in range(2):           # asking twice gives the same
            p = planner.plan("Gible", {"hp": 31, "spe": 31}, costume=True)
            self.assertEqual((sorted(p["uses"]), p["buys"], p["skipped"], p["costume"]), ([1, 2], [], {}, True))
        self.assertTrue(all(r["plan"] is None or 1 not in r["plan"]["uses"] for r in Planner(REF, mons).sweep(budget=.5)))
        r, = Planner(REF, mons).sweep(budget=.5, costume=True)         # each family you own a costume of, and nothing else
        self.assertEqual((r["line"], r["owned"], r["have"], r["count"], r["stats"]), ("Gible", 1, 2, 3, ["hp", "atk", "spe"]))
        self.assertTrue(costumes(self, r["plan"], mons))
        self.assertEqual(Planner(REF, mons[1:]).sweep(budget=.1, costume=True), [])
        with self.assertRaises(PlanError):
            Planner(REF, mons).plan("Abra", {"hp": 31}, costume=True)
        line = REF.line("Gible")
        ready = [dict(m, alpha=False, shiny=False, keep=False, hidden=False, ot=None, account_id=1) for m in mons]
        family, _, _, left = hunt.sort_out(REF, line, ready, {})
        self.assertEqual(([m["id"] for l in family.values() for m in l], left), ([3, 2], {"with a costume": 1}))

    def test_shinies_with_a_costume_can_be_asked_for(self):
        s = Store(Path(self.dir.name) / "l.db", REF)
        a = s.save_account("A")
        add = lambda g, ivs, **k: s.save_pokemon(dict({"account_id": a, "species": "Gible", "gender": g, "ivs": ivs, "nature": "Jolly"}, **k))
        plain = [add("F", [31, 31, 31, 0, 0, 0], costume=True), add("M", [0, 0, 0, 31, 31, 31])]
        gold = [add("F", [31, 31, 0, 0, 0, 0], costume=True, shiny=True), add("M", [0, 0, 0, 0, 0, 31], shiny=True)]
        app = object.__new__(server.App)
        old, server.App.store = getattr(server.App, "store", None), s
        self.addCleanup(setattr, server.App, "store", old)
        mons, _, spared = app.chosen({"costume": True, "shiny": True})
        self.assertEqual((sorted(p["id"] for p in mons), spared), (sorted(gold), []))
        r, = Planner(REF, mons).sweep(budget=.5, costume=True)
        self.assertEqual(sorted(r["plan"]["uses"]), sorted(gold))
        self.assertFalse(set(plain) & set(r["plan"]["uses"]))

    def test_without_one_it_has_to_be_bought_first(self):
        mons = [mon(2, "Gible", "M", (0, 0, 0, 0, 0, 31)), mon(3, "Gible", "F", (31, 0, 0, 0, 0, 0)), mon(4, "Charizard", "M", (31,) * 6, costume=True)]
        p = Planner(REF, mons).plan("Gible", {"hp": 31, "spe": 31}, costume=True)
        self.assertEqual(sum(b["costume"] for b in p["buys"]), 1)
        self.assertEqual(p["skipped"], {"with a costume": 1})
        costumes(self, p, mons)

    def test_random_plans_keep_exactly_one(self):
        rng, done, kinds = random.Random(SEED), 0, ["Garchomp", "Gible", "Dragonite", "Charizard", "Ditto", "Haxorus", "Lucario", "Snorlax", "Riolu"]
        for _ in range(25):
            mons = []
            for i in range(1, 26):
                s = rng.choice(kinds)
                mons.append(mon(i, s, None if s == "Ditto" else rng.choice("FM"), [31 if rng.random() < .35 else rng.randrange(31) for _ in STATS], nature=rng.choice(["Jolly", "Adamant", "Mild"]),
                                hidden=rng.random() < .3, costume=bool(REF.species[s].get("costume")) and rng.random() < .3))
            target = rng.choice(["Gible", "Dratini", "Charmander", "Riolu", "Snorlax"])
            mins = {s: 31 for s in rng.sample(STATS, rng.choice([2, 3, 4]))}
            nature, ability = rng.choice([None, "Jolly"]), rng.choice([None, REF.species[target]["hidden"]])
            p = Planner(REF, mons).plan(target, mins, nature, ability=ability, budget=.6, costume=True)
            for q in (p, p["partial"]):
                if q:
                    self.assertTrue(costumes(self, q, mons))
                    check(self, q, mins, nature, bool(ability))
                    done += not q["buys"]
            for r in Planner(REF, mons).sweep(budget=.05, costume=True):
                if r["plan"]:
                    self.assertTrue(costumes(self, r["plan"], mons))
                    check(self, r["plan"], {s: 31 for s in r["stats"]}, None, False)
                    self.assertEqual(r["plan"]["buys"], [])
            p = Planner(REF, mons).plan(target, mins, nature, budget=.2, partial=False)
            self.assertFalse(costumes(self, p, mons))
        self.assertGreater(done, 10)

    def test_the_server_passes_it_on(self):
        s = Store(Path(self.dir.name) / "s.db", REF)
        a = s.save_account("A")
        put = lambda species, g, ivs, **k: s.save_pokemon(dict(account_id=a, species=species, gender=g, ivs=ivs, **k))
        one, two = put("Garchomp", "F", [31, 31, 0, 0, 0, 0], costume=True), put("Gible", "M", [0, 0, 0, 0, 0, 31])
        app = server.App.__new__(server.App)
        app.store = s
        ask = {"species": "Gible", "ivs": {"hp": 31, "atk": 31}}
        r = app.api_plan(ask)
        self.assertEqual((r["already"], r["skipped"]), ({"id": one, "why": "with a costume"}, {"with a costume": 1}))
        self.assertTrue(r["buys"])
        self.assertFalse([n for n in app.api_plan(dict(ask, ivs={"def": 31, "spd": 31}))["notes"] if "costume button" in n])        # it has neither
        self.assertTrue([n for n in app.api_plan(dict(ask, ivs={"hp": 31, "spe": 31}))["notes"] if "costume button" in n])
        r = app.api_plan(dict(ask, ivs={"hp": 31, "spe": 31}, costume=True))
        self.assertEqual((sorted(r["uses"]), r["costume"], r["already"]), ([one, two], True, None))
        r, = app.api_sweep({"costume": True, "minimum": 31})["rows"]
        self.assertEqual((r["line"], r["have"], r["count"]), ("Gible", 2, 2))


if __name__ == "__main__":
    unittest.main()
