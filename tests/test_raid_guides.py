import re
import unittest
from datetime import datetime

from app import pictures, raids, server
from app.reference import NATURES, Reference

REF, GUIDES = Reference(), raids.load()
ME, ALT = {"id": 1, "ot": "Me"}, {"id": 2, "ot": "Alt"}


def mon(id, species, nature="Modest", ivs=(20, 20, 20, 31, 20, 31), moves=(), **k):
    return dict(dict(id=id, species=species, nature=nature, ivs=list(ivs), moves=list(moves), ability=None, level=100, evs=[6, 0, 0, 252, 0, 252], ot="Me", account_id=1, hidden=False), **k)


NIDO = {"species": "Nidoking", "moves": [["Earth Power"]], "nature": ["Modest"], "ability": ["Sheer Force"], "ivs": {"spa": [31, 31], "spe": [31, 31]}, "evs": [{"spa": 252, "spe": 252}]}
FAKE = {"species": "Infernape", "moves": [["Fake Tears"]]}


class Guides(unittest.TestCase):
    def test_every_name_is_real_and_every_team_is_whole(self):
        for r in GUIDES:
            self.assertIn(r["stars"], raids.RULES)
            self.assertEqual([len(p) for p in r["positions"]], [6] * 4, r["name"])
            self.assertTrue(all(len(t) == 5 for t in r["turns"]))
            for b in (b for p in r["positions"] for slot in p for b in slot):
                if "job" in b:
                    self.assertTrue(b.get("attack") or b.get("use") or b.get("has"), b)
                    self.assertLessEqual(set(b.get("use", ())), set(REF.moves))
                    self.assertLessEqual(set(b.get("attack", ())), set(REF.move_types.values()))
                    continue
                s = REF.species[b["species"]]
                self.assertLessEqual({m for c in b["moves"] for m in c} | set(b.get("nice", ())), set(REF.moves))
                self.assertLessEqual(set(b.get("ability", ())), {*s["abilities"], s["hidden"]}, (r["name"], b["species"]))
                self.assertLessEqual(set(b.get("nature", ())), set(NATURES))
                self.assertTrue(all(sum(e.values()) <= 510 for e in b.get("evs", ())))

    def test_an_old_choice_cant_move_the_characters_or_break_the_own_ot_rule(self):
        """One forgotten choice once sent every character to another position."""
        people = [{"id": i, "ot": "T%d" % i} for i in (1, 2, 3, 4)]
        kinds = ["Nidoking", "Weavile", "Milotic", "Gallade"]
        place = lambda n: {"species": n, "moves": [["Rest"]]}
        guide = [{"name": "Ditto", "strategy": "Y", "stars": 4, "own": 2, "turns": [[""] * 5], "positions": [[[place(k)], [place("Snorlax")], [place("Gengar")]] for k in kinds]}]
        mons = [mon(10 * a["id"] + j, s, ot=a["ot"], account_id=a["id"]) for a, k in zip(people, kinds) for j, s in enumerate((k, "Snorlax"))]
        mons += [mon(90 + i, "Gengar", ot="Else", account_id=4) for i in range(5)] + [mon(99, "Snorlax", ot="T2", account_id=2)]
        who = lambda picks: [(t["who"], t["own"], t["chosen"], t["aside"], [p["use"] for p in t["places"]]) for t in raids.board(REF, guide, mons, people, picks)[0]["teams"]]
        self.assertEqual([w[:2] for w in who({})], [(1, 2), (2, 2), (3, 2), (4, 2)])
        with_old = who({"Ditto|Y|0|1": 99, "Ditto|Y|0|2": 94, "Ditto|Y|0|0": 777})          # 99 would leave position 1 with one own-OT Pokemon; 777 is gone
        self.assertEqual([w[:2] for w in with_old], [(1, 2), (2, 2), (3, 2), (4, 2)])
        self.assertEqual(with_old[0][2:4], ([2], [99]))
        self.assertEqual(with_old[0][4][2], 94)
        self.assertEqual(who({"Ditto|Y|0|who": 2})[0][0], 2)                        # won there with this character, so it stays

    def test_the_page_scripts_share_no_names(self):
        """They all load into one page, where the same const in two files stops the whole app from starting."""
        seen = {}
        for f in sorted((server.WEB).glob("*.js")):
            for name in re.findall(r"^(?:const|let|class) (\w+)", f.read_text(encoding="utf-8"), re.M):
                self.assertNotIn(name, seen, f.name)
                seen[name] = f.name

    def test_raids_with_several_plans_say_which_to_trust(self):
        for r in GUIDES:
            plans = [x for x in GUIDES if (x["name"], x["stars"]) == (r["name"], r["stars"])]
            if len(plans) > 1:
                self.assertIn(r.get("trust"), (0, 1, 2, 3), (r["name"], r["strategy"]))
                self.assertTrue(r["trust"] == 3 or r.get("why"), (r["name"], r["strategy"]))
                self.assertTrue(any(x["trust"] < 3 for x in plans), r["name"])

    def test_every_raid_says_where_its_den_is(self):
        """web/raids.js reads the five regions out of the text the same way."""
        for r in GUIDES:
            found = re.findall(r"([^(]+) \((Kanto|Johto|Hoenn|Sinnoh|Unova)(?:, ([^)]*))?\)(?:, )?", r["where"])
            self.assertIn([region for _, region, _ in found], ([], ["Kanto", "Johto", "Hoenn", "Sinnoh", "Unova"]), r["name"])
            self.assertEqual("(" in r["where"], bool(found), r["name"])
            self.assertEqual(", ".join("%s (%s%s)" % (p, g, n and ", " + n) for p, g, n in found) or r["where"], r["where"])
            if "opens" in r:
                datetime.strptime(r["opens"], "%Y-%m-%dT%H:%MZ")

    def test_no_item_twice_among_first_choices(self):
        for r in GUIDES:
            for p in r["positions"]:
                items = [s[0]["item"] for s in p if s[0].get("item") not in (None, "Any", "No item")]
                self.assertEqual(len(items), len(set(items)), (r["name"], items))


    def test_every_item_has_a_picture(self):
        items = {b.get(k) for r in GUIDES for p in r["positions"] for s in p for b in s for k in ("item", "or_item")} - {None, "Any", "No item"}
        self.assertLessEqual(items, {*pictures.ITEMS, *pictures.OWN_ITEMS})


class Jobs(unittest.TestCase):
    """The event raids: a job for each turn, for whatever does it well."""
    FIRE = {"job": "Special Fire attack", "attack": ["Fire"], "side": "spa"}

    def test_misses_count(self):
        job = {"job": "Special Fire attack", "attack": ["Fire"], "side": "spa"}
        ape = mon(1, "Infernape", nature="Mild", moves=["Fire Blast", "Flamethrower"])
        row = lambda **more: raids.suits(REF, [ape], dict(job, **more), 75)[0]
        self.assertEqual((row()["move"], row()["chance"]), ("Flamethrower", 100))
        self.assertEqual((row(helped=["Sweet Scent"])["move"], row(helped=["Sweet Scent"])["chance"]), ("Fire Blast", 100))
        alone = raids.suits(REF, [mon(1, "Infernape", nature="Mild", moves=["Fire Blast"])], job, 75)[0]
        self.assertEqual((alone["move"], alone["chance"], alone["safer"], alone["status"]), ("Fire Blast", 85, "Flamethrower", "ready"))

    def test_the_guides_own_pokemon_come_first(self):
        job = {"job": "Sacred Sword", "attack": ["Fighting"], "side": "atk", "raised": True, "first": [{"species": "Gallade", "move": "Sacred Sword", "ability": "Sharpness", "any": True}]}
        fit = dict(nature="Adamant", ivs=(20, 31, 20, 20, 20, 31), evs=[6, 252, 0, 0, 0, 252])
        rows = raids.suits(REF, [mon(1, "Heracross", moves=["Close Combat"], **fit), mon(2, "Gallade", moves=["Close Combat"], ability="Steadfast", **fit), mon(3, "Gallade", moves=["Slash"], ability="Sharpness", **dict(fit, level=38)),
                                 mon(4, "Gallade", moves=["Sacred Sword", "Close Combat"], ability="Sharpness", **fit), mon(5, "Gallade", moves=["Close Combat"], ability="Sharpness")], job, 75)
        self.assertEqual([(r["id"], r["status"], r["move"]) for r in rows], [(4, "ready", "Sacred Sword"), (2, "ready", "Close Combat"), (3, "work", "Sacred Sword"), (1, "ready", "Close Combat"), (5, "off", "Close Combat")])
        self.assertEqual([r["better"] for r in rows[:3]], [[], [["ability", "Sharpness"], ["teach", "Sacred Sword"]], []])
        self.assertEqual(rows[2]["todo"], [["level", 75, 38], ["teach", "Sacred Sword"]])

    def test_pokemon_stay_with_the_character_that_has_them(self):
        people = [{"id": i, "ot": "Me"} for i in range(1, 5)]
        fire = [mon(i, "Typhlosion", moves=["Eruption"], account_id=5 - i) for i in range(1, 5)]
        r = raids.board(REF, [{"name": "Ditto", "strategy": "Y", "stars": 4, "own": 1, "event": True, "turns": [[""] * 5], "positions": [[[self.FIRE]]] * 4}], fire, people)[0]
        self.assertEqual([t["who"] for t in r["teams"]], [5 - t["places"][0]["use"] for t in r["teams"]])

    def test_speed_against_the_boss(self):
        fit = dict(nature="Adamant", ivs=(12, 31, 15, 21, 16, 31), evs=[2, 252, 0, 0, 0, 245])
        gallade = mon(1, "Gallade", moves=["Close Combat"], **dict(fit, level=38))
        job = {"job": "x", "attack": ["Fighting"], "side": "atk"}
        self.assertEqual(self.suits(dict(job, beat=194), gallade, level=75), [(1, "work", [["level", 76, 38]])])          # at 75 it would only tie
        self.assertEqual(self.suits(dict(job, beat=150), gallade, level=75), [(1, "work", [["level", 75, 38]])])
        r = {"speed": [388, 194], "turns": [["Tailwind", "", "", "", ""], ["x"] * 5]}
        c = {"hit": ["atk", "Fighting"], "todo": []}
        breloom = mon(2, "Breloom", **dict(fit, evs=[6, 252, 0, 0, 0, 252]))
        self.assertEqual(raids.race(REF, r, 0, breloom, c, 75), [192, 384, 388, False])
        self.assertEqual(raids.race(REF, r, 0, breloom, c, 75, True), [288, 576, 388, True])
        self.assertIsNone(raids.race(REF, {"turns": []}, 0, breloom, c, 75))
        fast = [r["id"] for r in raids.suits(REF, [breloom, mon(3, "Infernape", moves=["Close Combat"], **fit), mon(4, "Lucario", moves=["Close Combat"], **fit)], dict(job, beat=194, safe=230), 75)]
        self.assertEqual(fast[0], 3)
        slow = mon(5, "Breloom", moves=["Close Combat"], **dict(fit, evs=[6, 252, 0, 0, 0, 0]))
        rows = [r["id"] for r in raids.suits(REF, [slow, mon(4, "Lucario", moves=["Close Combat"], **fit), mon(3, "Infernape", moves=["Close Combat"], **fit)], dict(job, beat=194, safe=230), 75)]
        self.assertEqual(rows, [3, 4, 5])          # too slow is always worse than just fast enough
        self.assertEqual(raids.suits(REF, [mon(3, "Infernape", moves=["Close Combat"], **fit), mon(4, "Lucario", moves=["Close Combat"], **fit)], dict(job, beat=194), 75)[0]["id"], 4)

    def test_what_helps_you_hit(self):
        rows = [["Haze", "Sweet Scent"], ["x"], ["Gravity"], ["x"], ["Haze"], ["x"], ["x"], ["x"]]
        self.assertEqual([raids.helps(rows, i) for i in range(8)], [[], ["Sweet Scent"], ["Sweet Scent"], ["Sweet Scent", "Gravity"], ["Gravity"], ["Gravity"], ["Gravity"], []])

    def suits(self, job, *mons, level=60):
        return [(r["id"], r["status"], r["todo"]) for r in raids.suits(REF, list(mons), job, level)]

    def test_an_attack_needs_the_type_the_side_and_the_strength(self):
        rows = self.suits(self.FIRE, mon(1, "Typhlosion", moves=["Eruption"]), mon(2, "Typhlosion", nature="Adamant", moves=["Flare Blitz"]),
                          mon(3, "Sentret", moves=["Flamethrower"]), mon(4, "Chandelure", moves=["Shadow Ball"]), mon(5, "Chandelure", moves=["Flamethrower"], level=50))
        self.assertEqual(rows, [(1, "ready", []), (5, "work", [["level", 60, 50]])])

    def test_training_it_can_be_enough(self):
        self.assertEqual(self.suits(self.FIRE, mon(1, "Ponyta", moves=["Flamethrower"], evs=[0] * 6)), [(1, "work", [["train", "spa"]])])

    def test_strong_moves_dont_make_an_attacker(self):
        torkoal = mon(1, "Torkoal", nature="Brave", ivs=(27, 31, 17, 24, 14, 4), evs=[0, 252, 0, 6, 252, 0], moves=["Eruption"], ability="Drought")
        volcarona = mon(2, "Volcarona", nature="Quirky", ivs=(15,) * 6, evs=[0] * 6, moves=["Heat Wave"], level=60)
        moltres = mon(3, "Moltres", nature="Mild", moves=["Overheat"])
        rows = self.suits(self.FIRE, torkoal, volcarona, moltres)
        self.assertEqual((rows[0], {r[0]: r[1] for r in rows[1:]}), ((3, "ready", []), {1: "off", 2: "off"}))

    def test_prankster_tailwind_beats_being_on_that_character(self):
        guide = [{"name": "Ditto", "strategy": "Y", "stars": 3, "own": 0, "event": True, "turns": [], "positions": [[[{"job": "Tailwind", "use": ["Tailwind"]}]]]}]
        mons = [mon(1, "Aerodactyl", nature="Adamant", moves=["Tailwind"]), mon(2, "Murkrow", nature="Hardy", moves=["Tailwind"], ability="Prankster", account_id=2, ot="Alt")]
        self.assertEqual(raids.board(REF, guide, mons, [ME, ALT], who=1)[0]["teams"][0]["places"][0]["use"], 2)

    def test_the_one_prankster_does_tailwind(self):
        jobs = [[{"job": "Tailwind", "use": ["Tailwind"]}], [{"job": "Defog", "use": ["Defog"]}]]
        guide = [{"name": "Ditto", "strategy": "Y", "stars": 3, "own": 0, "event": True, "turns": [], "positions": [jobs]}]
        mons = [mon(1, "Murkrow", moves=["Tailwind", "Defog"], ability="Prankster"), mon(2, "Aerodactyl", moves=["Tailwind"]),
                mon(3, "Pidgeot", moves=["Tailwind"]), mon(4, "Skarmory", moves=["Defog"])]
        self.assertEqual([p["use"] for p in raids.board(REF, guide, mons, [ME])[0]["teams"][0]["places"]], [1, 4])

    def test_tailwind_and_speed(self):
        r = {"speed": 200, "turns": [["Tailwind", "", "", ""]] + [["Fire attack"] * 4] * 4}
        self.assertEqual([raids.to_beat(r, k) for k in range(5)], [100, 100, 100, 100, 200])

    def test_helpers(self):
        job = {"job": "Tailwind", "use": ["Tailwind"]}
        rows = self.suits(job, mon(1, "Pidgeot", moves=["Tailwind"]), mon(2, "Whimsicott", moves=["Tailwind"], ability="Prankster"), mon(3, "Snorlax"))
        self.assertEqual([r[0] for r in rows], [2, 1])
        self.assertEqual(self.suits({"job": "Haze", "use": ["Haze"], "no": "Prankster"}, mon(1, "Murkrow", moves=["Haze"], ability="Prankster")), [])
        self.assertEqual(self.suits({"job": "Sun", "use": ["Sunny Day"], "has": "Drought"}, mon(1, "Ninetales", ability="Drought")), [(1, "ready", [])])

    def test_the_six_are_different_and_gifts_stay_home(self):
        guide = [{"name": "Ditto", "strategy": "Y", "stars": 3, "own": 1, "event": True, "turns": [], "positions": [[[self.FIRE], [self.FIRE]]]}]
        mons = [mon(1, "Typhlosion", moves=["Eruption"], account_id=2, ot="Alt", ivs=[15] * 6), mon(2, "Chandelure", moves=["Flamethrower"], ot="Alt"),
                mon(3, "Chandelure", moves=["Flamethrower"], ot="Alt"), mon(4, "Ninetales", moves=["Flamethrower"], nature="Hardy")]
        t = raids.board(REF, guide, mons, [ME, ALT], who=1)[0]["teams"][0]
        self.assertEqual((sorted(p["use"] for p in t["places"])[1:], t["own"]), ([4], 1))
        self.assertNotIn(1, [p["use"] for p in t["places"]])


class Turns(unittest.TestCase):
    """The turn table shows what the player's own team does."""
    def test_every_turn_belongs_to_a_place_that_has_the_move(self):
        for r in GUIDES:
            spots = r.get("spots") or [[i] * 4 for i in range(6)]
            self.assertEqual(len(spots), len(r["turns"]), r["name"])
            for n in range(4):
                order = [row[n] for row in spots if row[n] is not None]
                self.assertEqual(order, sorted(order), r["name"])
                for row, cell in zip(spots, r["turns"]):
                    if row[n] is not None and cell[n][:1] != "(" and cell[n] != "Same as last turn":
                        slot = r["positions"][n][row[n]]
                        known = [m for b in slot for m in ([b["job"]] if "job" in b else [m for c in b["moves"] for m in c] + b.get("nice", []))]
                        self.assertTrue(any(m in cell[n] for m in known), (r["name"], n, cell[n]))

    def test_another_pokemon_brings_its_own_move(self):
        heatran = [r for r in GUIDES if r["name"] == "Heatran"]
        turn = lambda *mons: [t["turns"][1] for t in raids.board(REF, heatran, list(mons), [ME])[0]["teams"]]
        hera, nido = mon(1, "Heracross", moves=["Close Combat"]), mon(2, "Nidoking", moves=["Earth Power"], ability="Sheer Force")
        self.assertEqual(turn(hera), [("Close Combat", "Heracross"), ("Bulldoze", "Gliscor"), ("Close Combat", "Heracross"), ("Close Combat", "Heracross")])
        self.assertEqual(turn(nido)[2], ("Earth Power", "Nidoking"))
        self.assertEqual(turn()[2], ("Earth Power", "Nidoking"))          # nobody there yet: the guide's own

    def test_a_job_names_who_does_it(self):
        clefable = [r for r in GUIDES if r["name"] == "Clefable"]
        t = raids.board(REF, clefable, [mon(1, "Heracross", moves=["Close Combat"])], [ME])[0]["teams"][2]["turns"]
        self.assertEqual((t.count(("Close Combat", "Heracross")), t.count(("Fighting attack", None))), (1, 5))

    def test_the_guides_wording_stays_where_it_fits(self):
        a, b = {"species": "A", "moves": [["Aqua Tail", "Waterfall"]]}, {"species": "B", "moves": [["Overheat"]]}
        say = lambda cell, build, *moves: raids.said(cell, [a, b], build, {"moves": moves})
        self.assertEqual([say("Aqua Tail", a, "Waterfall"), say("Aqua Tail", a), say("Aqua Tail on the ally", a), say("Aqua Tail", b), say("(faints)", b)],
                         ["Waterfall", "Aqua Tail", "Aqua Tail on the ally", "Overheat", "(faints)"])


class Items(unittest.TestCase):
    """No two of the six can hold the same item, and attackers get what adds damage."""
    FIRE = {"job": "Special Fire attack", "attack": ["Fire"], "side": "spa"}

    def held(self, slots, *mons, event=True, stars=3):
        guide = [{"name": "Ditto", "strategy": "Y", "stars": stars, "own": 1, "event": event, "turns": [], "positions": [[[b] if isinstance(b, dict) else b for b in slots]]}]
        places = raids.board(REF, guide, list(mons), [ME])[0]["teams"][0]["places"]
        return {p["use"]: (p["item"], p["instead"]) for p in places}

    def test_six_fire_attackers_all_get_damage(self):
        names = ("Typhlosion", "Chandelure", "Ninetales", "Charizard", "Magmortar", "Volcarona")
        items = [i for i, _ in self.held([self.FIRE] * 6, *(mon(k, n, moves=["Fire Blast"]) for k, n in enumerate(names, 1))).values()]
        self.assertEqual(set(items), {"Choice Specs", "Life Orb", "Charcoal", "Flame Plate", "Expert Belt", "Wise Glasses"})

    def test_the_strongest_gets_the_most(self):
        held = self.held([self.FIRE] * 2, mon(1, "Ninetales", moves=["Flamethrower"]), mon(2, "Chandelure", moves=["Overheat"]))
        self.assertEqual(held, {1: ("Life Orb", None), 2: ("Choice Specs", None)})

    def test_gems_are_saved_for_the_high_raids(self):
        mons = [mon(1, "Ninetales", moves=["Flamethrower"]), mon(2, "Chandelure", moves=["Overheat"])]
        self.assertEqual([any("Gem" in i for i, _ in self.held([self.FIRE] * 2, *mons, stars=s).values()) for s in (3, 4, 5, 6)], [False, False, True, True])
        for r in raids.board(REF, [r for r in GUIDES if r["stars"] < 5], mons, [ME]):
            for position, t in zip(r["positions"], r["teams"]):
                for slot, p in zip(position, t["places"]):
                    asked = {b.get(k) for b in slot for k in ("item", "or_item")}
                    self.assertEqual([i for i in {p["item"], *p["options"]} - asked if "Gem" in str(i)], [], r["name"])

    def test_an_alternative_gives_way_to_a_teammates_item(self):
        slots = [{"species": "Excadrill", "moves": [["Drill Run"]], "item": "Choice Band"}], [NIDO, {"species": "Heracross", "moves": [["Close Combat"]], "item": "Choice Band"}]
        held = self.held(slots, mon(1, "Excadrill", moves=["Drill Run"]), mon(2, "Heracross", moves=["Close Combat"]), event=False, stars=5)
        self.assertEqual(held, {1: ("Choice Band", None), 2: ("Fighting Gem", "Choice Band")})

    def test_the_guides_second_item_comes_before_ours(self):
        slots = [{"species": "Excadrill", "moves": [["Drill Run"]], "item": "Ground Gem"}], [NIDO, {"species": "Gliscor", "moves": [["Earthquake"]], "item": "Ground Gem", "or_item": "Expert Belt"}]
        held = self.held(slots, mon(1, "Excadrill", moves=["Drill Run"]), mon(2, "Gliscor", moves=["Earthquake"]), event=False, stars=5)
        self.assertEqual(held[2], ("Expert Belt", None))

    def test_an_attacker_without_one_in_the_guide_gets_ours(self):
        slots = [{"species": "Excadrill", "moves": [["Drill Run"]], "item": "Choice Band"}], [{"species": "Heracross", "moves": [["Close Combat"]]}]
        held = self.held(slots, mon(1, "Excadrill", moves=["Drill Run"]), mon(2, "Heracross", moves=["Close Combat"]), event=False, stars=5)
        self.assertEqual(held[2], ("Fighting Gem", None))

    def test_all_the_options_can_be_browsed(self):
        slot = [{"species": "Heracross", "moves": [["Close Combat"]]}]
        guide = [{"name": "Ditto", "strategy": "Y", "stars": 5, "turns": [], "positions": [[slot]]}]
        for mons in ([mon(1, "Heracross", moves=["Close Combat"])], []):          # also before you have one
            self.assertEqual(raids.board(REF, guide, mons, [ME])[0]["teams"][0]["places"][0]["options"],
                             ["Choice Band", "Fighting Gem", "Life Orb", "Black Belt", "Fist Plate", "Expert Belt", "Muscle Band", "Choice Scarf", "Focus Sash"])
        self.assertLessEqual({"Muscle Band", "Wise Glasses"}, set(pictures.ITEMS))

    def test_a_scarf_only_where_it_is_needed(self):
        job = {"job": "Fast Fighting attack", "attack": ["Fighting"], "outspeed": 244}
        slow, fast = mon(1, "Mienshao", nature="Adamant", moves=["Close Combat"], evs=[0, 252, 0, 0, 0, 0]), mon(1, "Mienshao", nature="Jolly", moves=["Close Combat"], evs=[0, 252, 0, 0, 0, 252])
        self.assertEqual([self.held([job], p, stars=4)[1][0] for p in (slow, fast)], ["Choice Scarf", "Choice Band"])

    def test_helpers(self):
        held = lambda move: self.held([{"job": move, "use": [move]}], mon(1, "Smeargle", moves=[move]))[1][0]
        self.assertEqual([held(m) for m in ("Tailwind", "Light Screen", "Thief", "Trick")], ["Rocky Helmet", "Light Clay", "No item", None])

    def test_no_raid_ever_uses_one_twice(self):
        """Every guide, with each place filled by every one of its Pokemon in turn."""
        for r in GUIDES:
            for position in r["positions"]:
                for turn in range(max(map(len, position))):
                    mons, way = {}, []
                    for k, slot in enumerate(position):
                        b = turn % len(slot)
                        move = slot[b]["moves"][0][0] if "moves" in slot[b] else next((m for m in slot[b].get("use", raids.HITS) if "attack" not in slot[b] or REF.move_types[m] in slot[b]["attack"]), None)
                        mons[k] = mon(k, slot[b].get("species", "Smeargle"), moves=[move])
                        way.append({"id": k, "build": b, **({"move": move} if "job" in slot[b] else {})})
                    items = [i for i, _ in raids.items(REF, position, way, mons, 100, r.get("event")) if i not in (None, "Any", "No item")]
                    self.assertEqual(len(items), len(set(items)), (r["name"], items))
                    if r.get("event"):
                        asked = any(b.get("item") == "Choice Scarf" or "outspeed" in b for s in position for b in s)
                        self.assertTrue(asked or "Choice Scarf" not in items, r["name"])

    def test_a_choice_scarf_counts_for_speed(self):
        fit = dict(nature="Adamant", ivs=(1, 31, 1, 1, 1, 31), evs=[0, 252, 0, 0, 0, 252], level=100)
        mons = [mon(1, "Rampardos", moves=["Head Smash"], **fit), mon(2, "Aerodactyl", moves=["Stone Edge"], **fit)]
        job = {"job": "Attack", "attack": ["Rock"], "side": "atk", "beat": 216, "safe": 230}
        first = lambda **more: raids.suits(REF, mons, dict(job, **more), 75)[0]["id"]
        self.assertEqual((first(), first(scarf=True)), (2, 1))

    def test_raids_lower_stronger_pokemon(self):
        ram = mon(1, "Rampardos", nature="Lonely", ivs=(8, 30, 11, 15, 14, 31), evs=[0, 252, 0, 0, 6, 252], level=100)
        self.assertEqual([raids.inside(ram, n) for n in (60, 75, 95, 100)], [65, 80, 100, 100])
        self.assertEqual(raids.speed(REF, ram, raids.inside(ram, 75)), 173)          # its summary in a 4-star raid said 173
        self.assertEqual(raids.inside(dict(ram, level=78), 75), 78)

    def test_event_boss_speeds_fit_their_level(self):
        for r in GUIDES:
            if r.get("event") and "speed" in r and "Christmas" in r["kind"] and r["stars"] < 5:
                top, speeds = raids.BOSS[raids.RULES[r["stars"]][0]], r["speed"] if isinstance(r["speed"], list) else [r["speed"]]
                own = (2 * REF.species[r["name"]]["stats"][5] + 79) * top // 100 + 5
                self.assertTrue(all(min(abs(s / n - own) for n in (1, 1.5, 2, 3)) <= 4 for s in speeds), (r["name"], own, speeds))

    def test_damage_counts_what_the_boss_has_done(self):
        plan = lambda name, strategy: next(r for r in GUIDES if (r["name"], r["strategy"]) == (name, strategy))
        takes = lambda r, turn, *types: raids.takes(REF, r, turn - 1, types or ("Fire",))
        r = plan("Gardevoir", "2026 plan")
        self.assertLess(takes(r, 2)["spa"], .5)          # 115 Sp. Def and Calm Mind, against 65 Defense
        self.assertGreater(takes(r, 5)["spa"], takes(r, 5)["atk"])          # Wonder Room swaps them
        self.assertEqual(takes(r, 2, "Fighting", "Dark")["types"], {"Fighting": 1, "Dark": .25})
        self.assertEqual(takes(r, 3, "Fighting", "Dark")["types"], {"Fighting": .25, "Dark": 1})
        r = plan("Raichu", "FemboyMMO plan")
        self.assertEqual((takes(r, 2)["atk"], takes(r, 4)["atk"] < takes(r, 4)["spa"]), (1, True))          # Reflect from turn 4
        r = plan("Salamence", "2026-27 plan")
        self.assertEqual(takes(r, 1, "Ice", "Rock", "Dragon")["types"], {"Ice": 1, "Rock": .5, "Dragon": .5})
        self.assertEqual(takes(plan("Jirachi", "2026-27, Chinese guide"), 4, "Psychic", "Rock")["types"], {"Psychic": 1, "Rock": .5})
        self.assertLess(takes(plan("Tangrowth", "2026 plan"), 2)["atk"], .5)          # 125 Defense, 50 Sp. Def

    def test_choice_item_fits_the_attack(self):
        for species, move, item in (("Starmie", "Psychic", "Choice Specs"), ("Rhyperior", "Rock Wrecker", "Choice Band"), ("Cloyster", "Icicle Spear", "Loaded Dice"), ("Lapras", "Ice Beam", "Choice Specs")):
            job = {"job": "Attack", "attack": ["Rock", "Psychic", "Ice"], "item": "Loaded Dice" if "Ic" in move else "Choice Band"}
            p = mon(1, species, moves=[move])
            self.assertEqual(raids.items(REF, [[job]], [{"id": 1, "build": 0, "move": move}], {1: p}, 75, True)[0][0], item)

    def test_each_turn_has_its_own_numbers(self):
        for r in GUIDES:
            for row in [*r.get("takes", {}).values(), *([r["speed"]] if isinstance(r.get("speed"), list) else [])]:
                self.assertEqual(len(row), len(r["turns"]), (r["name"], r["strategy"]))
            self.assertTrue(set(r.get("swap", [])) | set(r.get("flip", [])) <= set(range(1, len(r["turns"]) + 1)))
            if r.get("event"):
                self.assertIn(r["name"], REF.species)

    def test_nothing_slow_after_togekiss_tailwind(self):
        r = next(r for r in GUIDES if r["name"] == "Togekiss" and r.get("event"))
        self.assertEqual(len(set(r["speed"][2:])), 1)
        self.assertEqual(r["speed"][2], 392)          # seen in a real raid: 196, and its Tailwind
        late = [s[0] for p in r["positions"] for s in p[2:] if "attack" in s[0] and s[0]["item"] != "Focus Sash"]          # a Sash lets a slow one take a hit first
        self.assertTrue(all(2 * b["safe"] >= r["speed"][2] for b in late))

    def test_planned_teams_hold_each_item_once(self):
        for r in (r for r in GUIDES if r.get("event") and (r["name"] in ("Togekiss", "Gardevoir", "Salamence") or r["strategy"].startswith("2026-27,"))):
            for n, position in enumerate(r["positions"]):
                held, species = [s[0]["item"] for s in position if "item" in s[0]], [s[0]["first"][0]["species"] for s in position if "first" in s[0]]
                self.assertEqual(len(set(held)), len(held), (r["name"], held))
                self.assertEqual(len(set(species)), len(species), (r["name"], species))
                self.assertEqual([row[n] for row in r["turns"]], [s[0]["job"] for s in position])

    def test_every_team_comes_from_a_guide(self):
        """Teams made for one player's own boxes stay out of the published app."""
        text = (server.ROOT / "data" / "raids.json").read_text(encoding="utf-8")
        for words in ("Not in the guide", "stand-in", "simulat", "changed here", "This version is our own"):
            self.assertNotIn(words, text)

    def test_sharpness_counts(self):
        sharp, plain = (raids.damage(REF, mon(1, "Gallade", ability=a), "Psycho Cut", 75, 252) for a in ("Sharpness", "Steadfast"))
        self.assertAlmostEqual(sharp, plain * 1.5)
        sharp, plain = (raids.damage(REF, mon(1, "Gallade", ability=a), "Close Combat", 75, 252) for a in ("Sharpness", "Steadfast"))
        self.assertAlmostEqual(sharp, plain)

    def test_jirachi_attacks_with_what_works_that_turn(self):
        plans = [r for r in GUIDES if r["name"] == "Jirachi" and r["strategy"].startswith("2026-27,")]
        self.assertEqual(len(plans), 3)
        for r in plans:
            for position in r["positions"]:
                for k, s in enumerate(position):
                    if k and "attack" in s[0]:          # turns 4 and 6 are the flipped ones, where Fire does nearly nothing
                        self.assertEqual(s[0]["attack"] == ["Fire"], k not in (3, 5))

    def test_five_star_jirachi_wants_level_100(self):
        mine = [r for r in GUIDES if r["name"] == "Jirachi"]
        self.assertEqual(mine[0]["stars"], 5)          # the one the page opens with
        self.assertTrue(all(r.get("level") == 100 for r in mine if r["stars"] == 5))
        self.assertEqual({r["level"] for r in raids.board(REF, mine, []) if r["stars"] == 5}, {100})

    def test_salamence_gets_past_its_tailwind(self):
        r = next(r for r in GUIDES if r["name"] == "Salamence" and r.get("event"))
        self.assertEqual([raids.to_beat(r, k) for k in range(6)], [114, 114, 228, 228, 228, 228])          # our Tailwind is up all the way, and turn 3 is fast enough for its own
        plan = next(x for x in GUIDES if x["strategy"] == "Blizzard plan")
        self.assertEqual(plan["speed"], [228, 228, 342, 684, 684, 684])          # nobody uses Haze there, so its +1 stays
        weavile = dict(mon(1, "Weavile", "Lonely", (20, 31, 15, 22, 26, 31), ["Ice Punch"]), evs=[6, 252, 0, 0, 0, 252])
        race = lambda turn: raids.race(REF, r, turn, weavile, {"hit": ["atk", "Ice"], "todo": []}, 75)
        self.assertEqual([race(k)[1] > race(k)[2] for k in (0, 3)], [True, True])          # Tailwind works on the turn it's used, seen in the raid

    def test_weather_ball_is_ice_only_in_snow(self):
        zapdos, job = mon(1, "Zapdos", moves=["Weather Ball"]), {"job": "Special Ice attack", "attack": ["Ice"], "side": "spa"}
        self.assertEqual([c["hit"] for c in raids.suits(REF, [zapdos], dict(job, helped=["Snow"]), 75)], [["spa", "Ice"]])
        self.assertEqual(raids.suits(REF, [zapdos], job, 75), [])
        self.assertEqual(raids.suits(REF, [zapdos], dict(job, attack=["Normal"]), 75), [])
        self.assertEqual([raids.chance({"ability": None}, "Blizzard", h) for h in ([], ["Snow"])], [70, 100])

    def test_training_list_follows_the_raid_rule(self):
        base = {"account_id": 1, "gender": "", "ability": "Pressure", "moves": ["Ice Punch"], "ot": None, "stock": False, "raider": None, "alpha": False, "shiny": False, "keep": False, "hidden": False, "species": "Weavile"}
        good = dict(base, id=1, nature="Lonely", level=49, ivs=[20, 31, 15, 22, 26, 31], evs=[6, 252, 0, 0, 0, 252])
        slow = dict(good, id=2, ivs=[20, 31, 15, 22, 26, 20])
        done = dict(good, id=3, level=100)
        r = next(r for r in GUIDES if r["name"] == "Salamence" and r.get("event"))
        slots = [[raids.suits(REF, [good, slow, done], s[0], 75) if "job" in s[0] else [] for s in p] for p in r["positions"]]
        x = raids.training(REF, r, 75, 80, [{"places": [{"use": None}] * 6}] * 4, slots, {p["id"]: p for p in (good, slow, done)})
        self.assertEqual([(s["id"], s["todo"], s["turns"]) for s in x["spare"]], [(1, [["level", 49, 80, 75]], [0, 1, 2, 3, 4, 5])])          # it has an Ice place on every turn

    def test_only_the_six_raid_natures_are_worth_training(self):
        p = lambda nature, atk=31, spa=31, spe=31, species="Glaceon": {"species": species, "nature": nature, "ivs": [1, atk, 1, spa, 1, spe]}
        for side, natures in (("atk", {"Adamant", "Lonely", "Naughty"}), ("spa", {"Modest", "Mild", "Rash"})):
            self.assertEqual({n for n in NATURES if raids.worth_training(p(n), side)}, natures)
        self.assertFalse(raids.worth_training(p("Rash", spa=15), "spa"))
        self.assertFalse(raids.worth_training(p("Rash", spe=26), "spa"))
        self.assertTrue(raids.worth_training(p("Rash", spa=25, spe=18, species="Articuno"), "spa"))          # items change a legendary's IVs
        self.assertTrue(raids.worth_training(p("Rash", spa=25, species="Heatran"), "spa"))

    def test_gardevoir_types_flip_every_turn(self):
        r = next(r for r in GUIDES if r["name"] == "Gardevoir" and r.get("event"))
        ref = Reference()
        self.assertNotIn("warning", r)
        self.assertFalse(any("Tailwind" in cell for row in r["turns"] for cell in row))          # its Trick Room would turn it against you
        for position in r["positions"]:
            for turn, slot in enumerate(position):
                b = slot[0]
                if "attack" in b:
                    types = {"Dark", "Bug", "Ghost"} if turn % 2 == 0 else {"Fighting", "Psychic"}
                    self.assertEqual(set(b["attack"]), types)
                    move = b["first"][0]["move"]
                    self.assertIn(ref.move_types[move], types)
                    self.assertEqual(raids.HITS[move][2], b["side"])
        self.assertEqual({row[k] for k, row in ((n, r["turns"][3]) for n in range(4))} & {"Trick Room", "Quash"}, {"Trick Room", "Quash"})

    def test_loaded_dice_for_moves_that_hit_several_times(self):
        slot = [{"job": "Attack", "attack": ["Ice", "Rock"], "side": "atk"}]
        def item(*who):
            mons = {i: mon(i, s, moves=[m], ability=a) for i, (s, m, a) in enumerate(who)}
            return [x for x, _ in raids.items(REF, [slot] * len(who), [{"id": i, "build": 0, "move": m} for i, (_, m, _) in enumerate(who)], mons, 75, True)]
        self.assertEqual(item(("Articuno", "Icicle Spear", "Pressure")), ["Loaded Dice"])
        self.assertEqual(item(("Cloyster", "Icicle Spear", "Skill Link")), ["Choice Band"])          # already hits 5 times
        self.assertEqual(item(("Rampardos", "Head Smash", "Mold Breaker"), ("Articuno", "Icicle Spear", "Pressure")), ["Choice Band", "Loaded Dice"])

    def test_every_suggestion_has_a_picture(self):
        every = {i for kind in raids.PLATES for side in ("atk", "spa") for i, _ in raids.boosts(side, kind, 100, True)} | {*raids.HELPERS, "Light Clay", "Choice Scarf"}
        self.assertLessEqual(every, {*pictures.ITEMS, *pictures.OWN_ITEMS})


class Matching(unittest.TestCase):
    def check(self, p, build=NIDO, level=95):
        return raids.check(REF, p, build, level)

    def test_ready_with_a_30(self):
        self.assertEqual(self.check(mon(1, "Nidoking", ivs=(1, 1, 1, 30, 1, 30), moves=["Earth Power"], ability="Sheer Force"))[0], "ready")

    def test_a_bit_under_is_close_enough_but_not_in_speed(self):
        status = lambda *ivs: self.check(mon(1, "Nidoking", ivs=ivs, moves=["Earth Power"], ability="Sheer Force"))[0]
        self.assertEqual([status(1, 1, 1, 27, 1, 30), status(1, 1, 1, 24, 1, 31), status(1, 1, 1, 31, 1, 29)], ["near", "off", "off"])
        exact = dict(NIDO, ivs={"spa": [28, 31]})        # the guide worked this one out, so it stays
        self.assertEqual(self.check(mon(1, "Nidoking", ivs=(1, 1, 1, 27, 1, 1), moves=["Earth Power"], ability="Sheer Force"), exact)[0], "off")

    def test_unfinished_ones_say_what_is_left(self):
        status, off, todo = self.check(mon(1, "Nidorino", ability="Rivalry", level=40, evs=[0] * 6))
        self.assertEqual((status == "off", ["evolve", "Nidoking"] in todo, ["level", 95, 40] in todo, ["evs"] in todo, ["teach", "Earth Power"] in todo), (bool(off), True, True, True, True))

    def test_what_cannot_change_is_off_the_guide(self):
        status, off, _ = self.check(mon(1, "Nidoking", nature="Adamant", ivs=(31, 31, 31, 12, 31, 31), ability="Sheer Force", moves=["Earth Power"]))
        self.assertEqual((status, off), ("off", [["iv", "spa", 12, 31, 31], ["nature", "Adamant"]]))

    def test_a_locked_hidden_ability_is_a_job(self):
        build = {"species": "Empoleon", "moves": [["Mist"]], "nature": ["Quiet"], "ability": ["Competitive"], "ivs": {"hp": [31, 31]}}
        pip = mon(1, "Prinplup", nature="Quiet", ivs=(31, 1, 1, 1, 1, 1), moves=["Mist"], ability="Torrent", level=16)
        status, off, todo = self.check(pip, build)
        self.assertEqual((status, off, todo[0]), ("work", [], ["unlock", "Competitive", "Ability Patch (Water)"]))
        tar = dict(build, species="Tyranitar", moves=[], ability=["Unnerve"])
        one = mon(2, "Tyranitar", nature="Quiet", ivs=(31, 1, 1, 1, 1, 1), ability="Sand Stream")
        self.assertEqual(self.check(one, tar)[:2], ("off", [["ability", "Sand Stream"]]))          # a pearl needs another one that has it
        rows = raids.candidates(REF, [one, mon(3, "Larvitar", ability="Sand Veil", hidden=True)], [tar], 95)
        self.assertIn(["unlock", "Unnerve", "Prismatic Pearl"], next(r for r in rows if r["id"] == 2)["todo"])

    def test_a_breed_has_a_cost_and_leaves_raid_pokemon_alone(self):
        box = [mon(i, s, gender=g, nature="Modest", ivs=ivs, evs=[0] * 6, level=10, shiny=False, alpha=False, keep=False, stock=False, raider=None, moves=[]) for i, s, g, ivs in
               ((1, "Nidoran♀", "F", (1, 1, 1, 31, 1, 1)), (2, "Nidoran♂", "M", (1, 1, 1, 1, 1, 31)))]
        app = server.App.__new__(server.App)
        app.store = type("S", (), {"pokemon": lambda s: box, "settings": lambda s: {"parent": 7000}})()
        ask = {"species": "Nidoran♂", "ivs": {"spa": 30, "spe": 30}}
        own, without = app.api_raid_cost(ask), app.api_raid_cost(dict(ask, spare=[1]))
        self.assertEqual((own["buys"], own["breeds"], own["cost"], sorted(own["uses"])), (0, 1, 25000, [1, 2]))          # two Power items and the gender
        self.assertEqual((1 in without["uses"], without["buys"], without["bought"]), (False, 1, 7000))

    def test_speed_rules_are_checked(self):
        build = {"species": "Darmanitan", "moves": [["Flare Blitz"]], "limits": {"spe": [None, 268]}}
        fast = mon(1, "Darmanitan", nature="Naughty", ivs=(16, 31, 30, 20, 29, 31), evs=[6, 252, 0, 0, 0, 252], moves=["Flare Blitz"])
        self.assertEqual(self.check(fast, build)[::2], ("work", [["stat", "spe", 289, None, 268, 168]]))
        light = {"species": "Sableye", "moves": [["Light Screen"]], "limits": {"spe": [294, None]}, "or_ability": "Prankster"}
        eye = dict(ivs=(31,) * 6, evs=[0] * 6, moves=["Light Screen"])
        self.assertEqual([self.check(mon(1, "Sableye", ability=a, **eye), light)[0] for a in ("Prankster", "Keen Eye")], ["ready", "off"])

    def test_final_stats_matter_more_than_ivs(self):
        build = {"species": "Hippowdon", "moves": [["Captivate"]], "ivs": {"spd": [31, 31]}, "nature": ["Calm"], "stats": {"hp": [357, 357], "spd": [203, 203], "spe": [189, None]}, "evs": [{"spd": 20, "spe": 252}]}
        hippo = lambda **k: self.check(mon(1, "Hippowdon", moves=["Captivate"], **k), build)
        self.assertEqual(hippo(nature="Calm", ivs=(31, 30, 20, 14, 31, 31), evs=[0, 0, 0, 0, 20, 252])[0], "ready")
        status, off, todo = hippo(nature="Docile", ivs=(27, 1, 1, 1, 25, 31), evs=[0] * 6)          # other IVs and nature, same stats
        self.assertEqual((status, off, todo[0][0]), ("work", [], "spread"))
        p = mon(1, "Hippowdon", nature="Docile", ivs=(27, 1, 1, 1, 25, 31))
        self.assertEqual([raids.stat_at(REF, p, "Hippowdon", raids.STATS.index(s), todo[0][1][s]) for s in ("hp", "spd")], [357, 203])
        self.assertEqual(hippo(nature="Docile", ivs=(1,) * 6, evs=[0] * 6)[0], "off")

    def test_items_change_a_legendary(self):
        build = {"species": "Heatran", "moves": [], "nature": ["Modest"], "ivs": {"spa": [31, 31], "spe": [31, 31]}}
        status, off, todo = self.check(mon(1, "Heatran", nature="Bold", ivs=(1, 1, 1, 9, 1, 31)), build)
        self.assertEqual((status, off, todo), ("work", [], [["ivs", "Magma Stones", 22, "spa"], ["herb", "Bold"]]))
        wish = {"species": "Jirachi", "moves": [], "nature": ["Calm"], "ivs": {"hp": [31, 31], "spe": [0, 10]}}
        self.assertEqual(self.check(mon(1, "Jirachi", nature="Gentle", ivs=(23, 17, 31, 9, 30, 31)), wish), ("work", [], [["ivs", "Blank Wish Tags", 29, "hp", "spe"], ["herb", "Gentle"]]))

    def test_a_low_iv_can_be_asked_for(self):
        slow = {"species": "Reuniclus", "moves": [["Focus Blast"]], "ivs": {"spe": [0, 0]}}
        self.assertEqual(self.check(mon(1, "Reuniclus", moves=["Focus Blast"]), slow)[0], "off")

    def test_team_keeps_to_own_ot_and_one_of_each_family(self):
        slots = [raids.candidates(REF, [mon(1, "Infernape", moves=["Fake Tears"], ot="Alt"), mon(2, "Infernape", moves=["Fake Tears"], level=50)], [FAKE], 95)] * 2
        _, own, way = raids.team(slots, ME, 1)
        self.assertEqual((own, [c["id"] for c in way if c]), (1, [2]))       # the unfinished one, because the raid needs it
        _, _, way = raids.team(slots, ME, 0)
        self.assertEqual([c["id"] for c in way if c], [1])

    def test_each_position_goes_to_the_character_it_suits(self):
        guide = [{"name": "Ditto", "strategy": "Y", "stars": 5, "positions": [[[NIDO], [FAKE]]], "turns": []}]
        mons = [mon(1, "Nidoking", moves=["Earth Power"], ability="Sheer Force", ot="Alt"), mon(2, "Infernape", moves=["Fake Tears"], ot="Alt")]
        t = raids.board(REF, guide, mons, [ME, ALT])[0]["teams"][0]
        self.assertEqual((t["who"], t["own"]), (2, 2))
        self.assertEqual(raids.board(REF, guide, mons, [ME, ALT], who=1)[0]["teams"][0]["own"], 0)
        self.assertEqual(raids.board(REF, guide, mons)[0]["teams"][0]["who"], None)

    def test_four_characters_go_in_together(self):
        people = [{"id": i, "ot": "OT%d" % i, "login": i} for i in range(1, 6)]
        guide = [{"name": "Ditto", "strategy": "Y", "stars": 5, "positions": [[[NIDO], [FAKE]]] * 4, "turns": []}]
        mons = [mon(i * 10 + k, s, moves=[m], ability="Sheer Force", ot="OT%d" % i, account_id=i) for i in (1, 2, 3, 5) for k, s, m in ((0, "Nidoking", "Earth Power"), (1, "Infernape", "Fake Tears"))]
        r = raids.board(REF, guide, mons, people)[0]
        self.assertEqual((r["together"], {t["who"] for t in r["teams"]}), (True, {1, 2, 3, 5}))
        for t in r["teams"]:
            self.assertEqual([p["use"] for p in t["places"]], [t["who"] * 10, t["who"] * 10 + 1])
        r = raids.board(REF, guide, mons[2:], people)[0]         # one short: left open rather than counted twice
        used = [p["use"] for t in r["teams"] for p in t["places"]]
        self.assertEqual((used.count(None), len(set(used))), (2, 7))
        for p in people[:4]:
            p["login"] = 1                                       # one login can't be in a raid four times
        self.assertFalse(raids.board(REF, guide, mons, people)[0]["together"])

    def test_every_build_says_what_to_train(self):
        for r in GUIDES:
            for b in (b for p in r["positions"] for slot in p for b in slot if "job" not in b):
                self.assertTrue(b.get("evs") or b.get("ev_any") or b.get("evs_idea"), (r["name"], b["species"]))
                self.assertLessEqual({*b.get("ev_any", ()), *b.get("no_evs", ()), *b.get("evs_idea", ())}, set(raids.STATS))

    def test_evs_the_guide_wants_kept_out(self):
        jynx = next(b for r in GUIDES if r["name"] == "Cresselia" for b in r["positions"][3][4])
        jynx = {k: v for k, v in jynx.items() if k != "stats"}
        todo = lambda *evs: self.check(mon(1, "Jynx", nature="Quirky", moves=["Lucky Chant"], evs=list(evs)), jynx, 100)[::2]
        self.assertEqual([todo(0, 0, 0, 0, 0, 0), todo(0, 252, 252, 0, 0, 0), todo(252, 0, 0, 0, 6, 0)], [("ready", []), ("ready", []), ("work", [["drop", "hp", "spd"]])])

    def test_the_players_own_choice_counts(self):
        guide = [{"name": "Ditto", "strategy": "Y", "stars": 5, "positions": [[[NIDO]]], "turns": []}]
        mons = [mon(1, "Nidoking", moves=["Earth Power"], ability="Sheer Force"), mon(2, "Nidoking", nature="Bold", moves=["Earth Power"], ability="Sheer Force")]
        place = raids.board(REF, guide, mons, [ME], {"Ditto|Y|0|0": 2})[0]["teams"][0]["places"][0]
        self.assertEqual((place["use"], next(c["status"] for c in place["found"] if c["id"] == 2)), (2, "picked"))


if __name__ == "__main__":
    unittest.main()
