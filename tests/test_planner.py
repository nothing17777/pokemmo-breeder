"""python3 -m unittest discover tests"""
import os
import random
import unittest

from app.planner import Planner, PlanError, can_pair, pair_odds
from app.reference import GROW, POWER, STATS, Reference

REF = Reference()
SEED = int(os.environ.get("SEED", 3))


def mon(i, species, gender, ivs=(0,) * 6, **kw):
    return dict(id=i, species=species, gender=gender, ivs=list(ivs), moves=kw.pop("moves", []), **kw)


def check(case, plan, mins, nature=None, hidden=False):
    """Replay a plan from the rules alone, without trusting the planner's own bookkeeping."""
    used = []

    def walk(n):
        if n["how"] != "breed":
            if n["how"] == "own":
                used.append(n["id"])
            species = n["species"].split(" / ")[0]
            s = REF.species.get(species)
            line = REF.line(species) if s and species != "Ditto" else None
            return dict(line=line, species=species, gender=n["gender"], range=n["range"], known=set(n["moves"]) | set(n["teach"]),
                        nature=n["nature"], hidden=n["hidden"], groups=set(REF.groups(line)) if line else None)
        a, b = walk(n["main"]), walk(n["partner"])
        case.assertEqual(len(n["items"]), 2)
        if a["line"] and b["line"]:
            if REF.male(a["line"]) is None:
                case.assertEqual(a["line"], b["line"])
            else:
                case.assertEqual((a["gender"], b["gender"]), ("F", "M"))
                case.assertTrue(a["groups"] & b["groups"], (a["species"], b["species"]))
        elif b["species"] != "Ditto" and a["line"]:
            case.assertRegex(b["species"], "any |knows|baby of")
        rng = []
        for i, st in enumerate(STATS):
            x, y = a["range"][i], b["range"][i]
            rng.append(x if n["items"][0] == POWER[st] else y if n["items"][1] == POWER[st]
                       else [min(x[0], y[0]), max(x[1], y[1])])
        case.assertEqual(rng, n["range"])
        got_nature = (a["nature"] if n["items"][0] == "Everstone" else
                      b["nature"] if n["items"][1] == "Everstone" else None)
        if n["nature"]:
            case.assertEqual(n["nature"], got_nature)
        for mv in n["moves"]:
            case.assertIn(mv, a["known"] | b["known"])
            if n["line"]:
                case.assertIn(mv, REF.egg_moves(n["line"]) | REF.natural(n["line"]))
        if n["hidden"]:
            case.assertTrue(a["hidden"] and a["line"] == n["line"] or b["hidden"] and b["line"] == n["line"])
        for st in n["stats"]:
            case.assertGreaterEqual(rng[STATS.index(st)][0], mins[st])
        return dict(line=n["line"], species=n["species"], gender=n["gender"], range=rng,
                    known=set(n["moves"]) | set(n["teach"]), nature=n["nature"], hidden=n["hidden"],
                    groups=set(REF.groups(n["line"])) if n["line"] else set())

    walk(plan["tree"])
    case.assertEqual(len(used), len(set(used)), "a Pokémon was used twice")


class Rules(unittest.TestCase):
    def test_pairs(self):
        bad = lambda a, b: can_pair(REF, a, b)[0]
        self.assertIsNone(bad(mon(1, "Charmander", "M"), mon(2, "Magikarp", "F")))
        self.assertIsNone(bad(mon(1, "Ditto", "N"), mon(2, "Beldum", "N")))
        self.assertTrue(bad(mon(1, "Heracross", "M"), mon(2, "Tyranitar", "F")))
        self.assertTrue(bad(mon(1, "Tyranitar", "M"), mon(2, "Tyranitar", "M")))
        self.assertTrue(bad(mon(1, "Beldum", "N"), mon(2, "Magnemite", "N")))
        self.assertTrue(bad(mon(1, "Entei", "N"), mon(2, "Ditto", "N")))
        self.assertTrue(bad(mon(1, "Riolu", "F"), mon(2, "Ditto", "N")))
        self.assertTrue(bad(mon(1, "Ditto", "N"), mon(2, "Ditto", "N")))

    def test_odds_match_the_wiki_table(self):
        a, b = mon(1, "Gible", "F", [30] * 6), mon(2, "Gible", "M", [10] * 6)
        for items, high in (((None, None), .25), ((POWER["hp"], None), .2), ((POWER["hp"], POWER["atk"]), .125)):
            dist = dict(map(tuple, pair_odds(REF, a, b, *items)["dist"][5]))
            self.assertAlmostEqual(dist[30], high, 3)
            self.assertAlmostEqual(dist[10], high, 3)
            self.assertAlmostEqual(dist[20], 1 - 2 * high, 3)

    def test_shiny_pairs(self):
        a, b = dict(mon(1, "Gible", "F", [30] * 6), shiny=True), dict(mon(2, "Gible", "M", [10] * 6), shiny=True)
        for items, high, low in (((None, None), 3 / 6, 1 / 6), ((POWER["hp"], None), 2.5 / 5, .5 / 5), ((POWER["hp"], POWER["atk"]), 2 / 4, 0)):
            dist = dict(map(tuple, pair_odds(REF, a, b, *items)["dist"][5]))
            self.assertAlmostEqual(dist[30], high, 3)
            self.assertAlmostEqual(dist.get(10, 0), low, 3)
            self.assertAlmostEqual(sum(dist.values()), 1, 3)

    def test_joint_odds(self):
        a, b = mon(1, "Gible", "F", [31, 31, 0, 0, 0, 0]), mon(2, "Gible", "M", [31, 0, 0, 0, 0, 0])
        r = pair_odds(REF, a, b, POWER["atk"], None, {"hp": 31, "atk": 31})
        self.assertEqual(r["success"], 1)


class Plans(unittest.TestCase):
    def plan(self, mons, species, stats=(), nature=None, minimum=31, **kw):
        mins = {s: minimum for s in stats}
        p = Planner(REF, mons).plan(species, mins, nature, **kw)
        check(self, p, mins, nature)
        return p

    def test_two_parents(self):
        p = self.plan([mon(1, "Gible", "F", [31, 0, 0, 0, 0, 0]), mon(2, "Dratini", "M", [0, 31, 0, 0, 0, 0])],
                      "Garchomp", ["hp", "atk"])
        self.assertEqual((p["breeds"], p["buys"], p["cost"]), (1, [], 20_000))

    def test_shared_iv_needs_no_item(self):
        p = self.plan([mon(1, "Gible", "F", [31, 0, 0, 0, 0, 0]), mon(2, "Dratini", "M", [31, 31, 0, 0, 0, 0])],
                      "Gible", ["hp", "atk"])
        self.assertEqual(p["items"], {"Power Bracer": 1})

    def test_30_counts_when_accepted(self):
        mons = [mon(1, "Gible", "F", [30, 0, 0, 0, 0, 0]), mon(2, "Gible", "M", [0, 30, 0, 0, 0, 0])]
        self.assertTrue(self.plan(mons, "Gible", ["hp", "atk"])["buys"])
        self.assertFalse(self.plan(mons, "Gible", ["hp", "atk"], minimum=30)["buys"])

    def test_egg_move_from_either_parent(self):
        for g in "MF":
            other = "F" if g == "M" else "M"
            p = self.plan([mon(1, "Gible", g, moves=["Thrash"]), mon(2, "Gible", other, [31, 0, 0, 0, 0, 0])], "Garchomp", ["hp"], moves=["Thrash"])
            self.assertEqual((p["breeds"], p["buys"], p["moves"]), (1, [], ["Thrash"]))

    def test_egg_move_relay(self):
        mv = "Stomp"          # Larvitar's egg move, from another line
        p = self.plan([mon(1, "Tyranitar", "F"), mon(2, "Rhydon", "M", moves=[mv])], "Tyranitar", moves=[mv])
        self.assertEqual((p["breeds"], p["buys"], p["moves"]), (1, [], [mv]))

    def test_level_and_tm_moves_do_not_need_breeding(self):
        p = self.plan([mon(1, "Tyranitar", "F", [31] * 6)], "Tyranitar", ["hp"], moves=["Earthquake", "Crunch"])
        self.assertEqual({x["move"] for x in p["later"]}, {"Earthquake", "Crunch"})

    def test_impossible_move(self):
        with self.assertRaises(PlanError):
            self.plan([], "Tyranitar", moves=["Spore"])

    def test_either_parent_of_the_family_passes_a_hidden_ability(self):
        dad = [mon(1, "Tyranitar", "M", hidden=True), mon(2, "Tyranitar", "F")]
        p = self.plan(dad, "Tyranitar", ability="Unnerve", gender="F")
        self.assertEqual((p["buys"], p["hidden"], sorted(p["uses"])), ([], True, [1, 2]))
        other = [mon(1, "Charizard", "M", hidden=True), mon(2, "Tyranitar", "F"), mon(3, "Ditto", "N", hidden=True)]
        self.assertTrue(self.plan(other, "Tyranitar", ability="Unnerve", gender="F")["buys"])

    def test_father_of_the_same_family_can_pass_a_hidden_ability(self):
        mum, dad = mon(1, "Tyranitar", "F"), mon(2, "Tyranitar", "M", hidden=True)
        self.assertTrue(pair_odds(REF, mum, dad)["hidden"])
        self.assertFalse(pair_odds(REF, mum, mon(3, "Charizard", "M", hidden=True))["hidden"])
        self.assertFalse(pair_odds(REF, mum, mon(4, "Ditto", "N", hidden=True))["hidden"])

    def test_protected_pokemon_are_never_used(self):
        for flag in ("keep", "shiny"):
            p = self.plan([mon(1, "Gible", "F", [31] * 6, **{flag: True})], "Gible", ["hp"])
            self.assertNotIn(1, p["uses"])

    def test_gallade_must_hatch_male(self):
        p = self.plan([mon(1, "Kirlia", "F", [31, 0, 0, 0, 0, 0]), mon(2, "Ditto", "N", [0, 31, 0, 0, 0, 0])],
                      "Gallade", ["hp", "atk"])
        self.assertEqual(p["tree"]["gender"], "M")

    def test_gender_decides_which_nidoran(self):
        nido = [mon(1, "Nidoran♀", "F", [31, 0, 0, 0, 0, 0]), mon(2, "Nidoran♂", "M", [0, 31, 0, 0, 0, 0])]
        for want, hatches, gender in (("Nidoking", "Nidoran♂", "M"), ("Nidoqueen", "Nidoran♀", "F")):
            p = self.plan(nido, want, ["hp", "atk"])
            self.assertEqual((p["buys"], p["tree"]["species"], p["tree"]["gender"], p["fees"], sorted(p["uses"])), ([], hatches, gender, 5000, [1, 2]))
        self.assertEqual(pair_odds(REF, *nido)["baby"], "Nidoran♀ or Nidoran♂")

    def test_trades_name_the_accounts(self):
        p = self.plan([mon(1, "Gible", "F", [31, 0, 0, 0, 0, 0], account_id=1),
                       mon(2, "Gible", "M", [0, 31, 0, 0, 0, 0], account_id=2)], "Gible", ["hp", "atk"])
        self.assertEqual(len(p["trades"]), 1)

    def test_ditto_only_lines(self):
        p = self.plan([], "Braviary", ["hp", "spa"], "Jolly")
        self.assertTrue(p["buys"])

    def test_pokemmo_differs_from_the_original_games(self):
        def why(a, b):
            m = lambda i, s, g: {"id": i, "species": s, "gender": g, "shiny": False}
            return can_pair(REF, m(1, *a), m(2, *b))[0]
        self.assertIsNone(why(("Nidoqueen", "F"), ("Nidoking", "M")))
        self.assertIsNone(why(("Beldum", "N"), ("Metagross", "N")))
        self.assertIsNotNone(why(("Beldum", "N"), ("Magnemite", "N")))
        self.assertIsNotNone(why(("Zapdos", "N"), ("Ditto", "N")))

    def test_babies_and_legendaries_are_never_parents(self):
        for s in REF.by_id.values():
            if s["baby"]:
                self.assertFalse(s["breeds"], s["name"])
                self.assertIn(GROW[s["name"]], can_pair(REF, mon(1, s["name"], "F"), mon(2, "Ditto", None))[0])
        riolu = [mon(1, "Riolu", "F", (31, 0, 0, 0, 0, 0)), mon(2, "Riolu", "M", (0, 31, 0, 0, 0, 0))]
        r = self.plan(riolu, "Lucario", ("hp", "atk"))
        self.assertTrue(r["tree"]["main"]["evolve"] and "happiness" in r["tree"]["main"]["grow"])

    def test_starters_and_gifts_are_never_bred(self):
        gift = mon(1, "Garchomp", "F", (15,) * 6)
        self.assertIn("gift", can_pair(REF, gift, mon(2, "Garchomp", "M"))[0])
        self.assertIsNone(can_pair(REF, mon(3, "Garchomp", "F", (15, 15, 15, 15, 15, 14)), mon(2, "Garchomp", "M"))[0])
        r = self.plan([dict(gift, stock=True), mon(2, "Garchomp", "M", (15, 31, 0, 0, 0, 0))], "Garchomp", ("hp", "atk"), minimum=15)
        self.assertNotIn(1, r["uses"])

    def test_moves_as_they_are_in_pokemmo(self):
        gible = [mon(1, "Gible", "F", [31] * 6)]
        # An egg move in the original games, a TM or tutor move in PokeMMO, so nothing has to be bred for it.
        r = self.plan(gible, "Garchomp", ("hp",), moves=["Outrage", "Aqua Tail"])
        self.assertEqual((r["breeds"], {m["move"]: m["how"] for m in r["later"]}), (0, {"Outrage": "level 47", "Aqua Tail": "move tutor"}))
        self.assertIn("Light Ball", " ".join(self.plan([], "Pikachu", ("hp",), moves=["Volt Tackle"])["notes"]))
        for name, move, why in (("Pikachu", "Heart Stamp", "event"), ("Gible", "Surf", "can't learn")):
            with self.assertRaisesRegex(PlanError, why):
                self.plan([], name, ("hp",), moves=[move])

    def test_random_boxes(self):
        names = [n for n, s in REF.species.items() if s["breeds"]]
        rng = random.Random(SEED)
        for _ in range(30):
            mons = []
            for i in range(rng.choice([0, 5, 40, 150])):
                n = rng.choice(names)
                m = REF.species[n]["male"]
                g = "N" if m is None else "M" if rng.random() < m else "F"
                mons.append(mon(i, n, g, [rng.choice([31, 31, rng.randrange(31)]) for _ in STATS],
                                nature=rng.choice(["Jolly", "Adamant", "Hardy"]), hidden=rng.random() < .2,
                                moves=rng.sample(REF.moves, 4), account_id=i % 4))
            t = rng.choice([n for n in names if n != "Ditto"])
            stats = rng.sample(STATS, rng.randrange(1, 6))
            egg = sorted(REF.egg_moves(REF.line(t)))
            self.plan(mons, t, stats, rng.choice([None, "Jolly"]), moves=rng.sample(egg, min(len(egg), rng.randrange(3))),
                      ability=REF.species[t]["hidden"] if rng.random() < .3 else None)


if __name__ == "__main__":
    unittest.main()
