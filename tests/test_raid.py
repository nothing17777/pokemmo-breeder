import json
import sqlite3
import tempfile
import unittest

from app import server
from app.reference import Reference, raid, support
from app.store import Store


def p(nature, ivs, species="Garchomp", **k):
    return dict({"species": species, "nature": nature, "ivs": ivs, "gender": "M", "moves": [], "account_id": 1}, **k)


class Raid(unittest.TestCase):
    def test_rule(self):
        atk, spa = [1, 30, 1, 2, 3, 31], [1, 5, 1, 30, 3, 30]
        for n in ("Adamant", "Lonely", "Naughty", "Jolly", "Hasty", "Naive"):
            self.assertEqual(raid(p(n, atk)), "physical", n)
        for n in ("Brave", "Timid", "Modest", "Hardy", "Bold", None):       # lowers speed or attack, or raises neither
            self.assertIsNone(raid(p(n, atk)), n)
        for n in ("Modest", "Mild", "Rash", "Timid", "Hasty", "Naive"):
            self.assertEqual(raid(p(n, spa)), "special", n)
        for n in ("Quiet", "Jolly", "Adamant", "Calm"):
            self.assertIsNone(raid(p(n, spa)), n)
        self.assertIsNone(raid(p("Adamant", [31, 29, 31, 31, 31, 31])))
        self.assertIsNone(raid(p("Adamant", [31, 31, 31, 31, 31, None])))
        self.assertIsNone(raid(p("Adamant", atk, "Ditto")))

    def test_strong_moves_count_as_types(self):
        ref, ivs = Reference(), [0, 31, 0, 31, 0, 31]
        darm = p("Adamant", ivs, "Darmanitan", moves=["Superpower", "Flare Blitz", "Extrasensory", "Taunt"])
        self.assertEqual(ref.hits(darm), {"Fighting": "Superpower", "Fire": "Flare Blitz"})
        self.assertEqual(ref.hits(p("Modest", ivs, "Garchomp", moves=["Earthquake"])), {})        # physical move on a special raider
        self.assertEqual(ref.hits(p("Jolly", ivs, "Cloyster", moves=["Icicle Spear", "Bite"])), {"Ice": "Icicle Spear"})

    def test_raid_support(self):
        self.assertTrue(support(p("Bold", [0] * 6, "Murkrow", ability="Prankster")))
        self.assertFalse(support(p("Bold", [0] * 6, "Murkrow", ability="Insomnia", level=90)))
        gothitelle = p("Bold", [0] * 6, "Gothitelle", ability="Frisk", moves=["Heal Block", "Fake Tears"])
        self.assertTrue(support(dict(gothitelle, level=60)))
        self.assertFalse(support(dict(gothitelle, level=59)))

    def test_the_players_own_mark_wins(self):
        good, bad = [0, 31, 0, 0, 0, 31], [1, 2, 3, 4, 5, 6]
        for mark, ivs, raids, helps, safe in ((None, good, "physical", False, True), ("no", good, None, False, False), ("physical", bad, "physical", False, True),
                                              ("special", good, "special", False, True), ("support", bad, None, True, True), (None, bad, None, False, False)):
            with tempfile.TemporaryDirectory() as d:
                a = self.app(d + "/x.db")
                a.store.save_account("one")
                a.store.save_pokemon(p("Jolly", ivs, raider=mark))
                q = a.state()["pokemon"][0]
                self.assertEqual((q["raider"], q["raid"], q["support"]), (mark, raids, helps))
                self.assertEqual(not a.chosen({})[0], safe, mark)
                self.assertEqual(len(a.chosen({"use_raid": True})[0]), 1)
                with self.assertRaises(ValueError):
                    a.store.save_pokemon(p("Jolly", good, raider="maybe"))

    def test_any_raid_nature_picks_one_and_carries_it_through(self):
        with tempfile.TemporaryDirectory() as d:
            a = self.app(d + "/x.db")
            a.store.save_account("one")
            a.store.save_pokemon(p("Lonely", [0, 0, 0, 0, 0, 30], gender="F"))
            a.store.save_pokemon(p("Brave", [0, 31, 0, 0, 0, 0]))
            a.store.save_pokemon(p("Hardy", [0, 30, 0, 0, 0, 31], "Ditto"))
            r = a.api_plan({"species": "Garchomp", "ivs": {"atk": 30, "spe": 30}, "nature": "raid-atk"})
            self.assertFalse(r["buys"])
            self.assertEqual(r["nature"], "Lonely")
            a.store.save_pokemon(p("Hasty", [0, 0, 0, 0, 0, 30], gender="F"), 1)
            self.assertTrue(a.api_plan({"species": "Garchomp", "ivs": {"atk": 30, "spe": 30}, "nature": "raid-atk"})["buys"])
            self.assertEqual(sorted(server.RAID["raid-atk"]), ["Adamant", "Jolly", "Lonely", "Naughty"])
            self.assertEqual(sorted(server.RAID["raid-spa"]), ["Mild", "Modest", "Rash", "Timid"])

    def test_alpha_uses_only_alphas_and_never_a_shiny(self):
        goal = {"species": "Garchomp", "ivs": {"atk": 31, "spe": 31}, "alpha": True}
        with tempfile.TemporaryDirectory() as d:
            a = self.app(d + "/x.db")
            a.store.save_account("one")
            a.store.save_pokemon(p("Hardy", [0, 31, 0, 0, 0, 0], gender="F", alpha=True))
            a.store.save_pokemon(p("Hardy", [0, 0, 0, 0, 0, 31]))                             # not an Alpha
            a.store.save_pokemon(p("Hardy", [0, 0, 0, 0, 0, 31], alpha=True, shiny=True))
            self.assertTrue(a.api_plan(goal)["buys"])
            for tick in ({}, {"use_alpha": True}, {"use_raid": True, "use_alpha": True}):     # shinies stay out whatever is ticked
                self.assertNotIn(3, a.api_plan(dict(goal, alpha=False, **tick))["uses"])
            a.store.save_pokemon(p("Hardy", [0, 0, 0, 0, 0, 31], alpha=True))
            r = a.api_plan(goal)
            self.assertEqual((r["buys"], sorted(r["uses"])), ([], [1, 4]))

    def test_accounts_that_share_a_box(self):
        with tempfile.TemporaryDirectory() as d:
            a = self.app(d + "/x.db")
            for n in ("one", "two", "three", "four"):
                a.api_account({"name": n})
            logins = lambda: [x["login"] for x in a.store.accounts()]
            self.assertEqual(logins(), [1, 2, 3, 4])
            a.api_account({"id": 2, "name": "two", "shares": 1})
            a.api_account({"id": 3, "name": "three", "shares": 2})
            self.assertEqual(logins(), [1, 1, 1, 4])
            a.api_account({"id": 3, "name": "3", "shares": 1})      # saved again unchanged
            self.assertEqual(logins(), [1, 1, 1, 4])
            for who, acc in (("F", 2), ("M", 3), ("M", 4)):
                a.store.save_pokemon(p("Hardy", [31 if s == acc else 0 for s in (2, 3, 4)] + [0, 0, 0], gender=who, account_id=acc))
            r = a.api_plan({"species": "Gible", "ivs": {"hp": 31, "atk": 31}, "home": 2})
            self.assertEqual([(t["from"], t["to"], t["box"]) for t in r["trades"]], [(3, 2, True)])
            a.api_account({"id": 1, "name": "one", "shares": None})
            self.assertEqual(logins(), [1, 2, 2, 4])

    def app(self, path):
        a = server.App.__new__(server.App)
        a.store = Store(path, server.REF)
        return a

    def test_left_out_of_plans_until_allowed_and_shown_as_owned(self):
        with tempfile.TemporaryDirectory() as d:
            a = self.app(d + "/x.db")
            a.store.save_account("one")
            a.store.save_pokemon(p("Adamant", [0, 31, 0, 0, 0, 31]))
            mother = a.store.save_pokemon(p("Hardy", [31, 0, 0, 0, 0, 0], gender="F"))
            goal = {"species": "Gible", "ivs": {"atk": 31, "hp": 31}}
            r = a.api_plan(goal)
            self.assertTrue(r["buys"])
            self.assertIn("raid and trained Pokémon, you'd need to get nothing", r["notes"][0])
            self.assertFalse(a.api_plan(dict(goal, use_raid=True))["buys"])
            r = a.api_plan({"species": "Garchomp", "ivs": {"atk": 31, "spe": 31}})
            self.assertEqual((r["already"]["why"], r["skipped"]["raid Pokémon"]), ("raid Pokémon", 1))
            made = a.store.save_pokemon(p("Bold", [0, 31, 0, 0, 0, 0], evs=[252, 0, 252, 0, 6, 0]))
            r = a.api_plan(goal)
            self.assertEqual((bool(r["buys"]), r["skipped"]["EV trained"]), (True, 1))
            a.store.save_pokemon(p("Bold", [0, 31, 0, 0, 0, 0], evs=[0, 60, 0, 0, 0, 12]), made)       # a few EVs from battles
            self.assertFalse(a.api_plan(goal)["buys"])
            self.assertRaises(ValueError, a.store.save_pokemon, p("Bold", [0] * 6, evs=[300, 0, 0, 0, 0, 0]))
            a.store.delete_pokemon(made)
            one = next(m for m in a.store.pokemon() if m["id"] != mother)
            a.store.save_pokemon(dict(one, stock=True), one["id"])          # the override
            self.assertFalse(a.api_plan(goal)["buys"])

    def test_older_lists_are_upgraded(self):
        with tempfile.TemporaryDirectory() as d:
            c = sqlite3.connect(d + "/x.db")
            c.executescript("""CREATE TABLE accounts (id INTEGER PRIMARY KEY, name TEXT); INSERT INTO accounts VALUES (1,'a');
              CREATE TABLE pokemon (id INTEGER PRIMARY KEY, account_id INTEGER, species TEXT, gender TEXT, nature TEXT, ability TEXT, level INTEGER,
              ivs TEXT, moves TEXT, hidden INTEGER, shiny INTEGER, alpha INTEGER, keep INTEGER, note TEXT, added TEXT);""")
            c.execute("INSERT INTO pokemon VALUES (1,1,'Garchomp','M','Jolly',NULL,5,?,'[]',0,0,0,0,'','')", (json.dumps([31] * 6),))
            c.commit(), c.close()
            self.assertEqual(self.app(d + "/x.db").state()["pokemon"][0]["raid"], "physical")


if __name__ == "__main__":
    unittest.main()
