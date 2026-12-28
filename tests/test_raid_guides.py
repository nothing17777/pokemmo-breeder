import unittest

from app import pictures, raids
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

    def suits(self, job, *mons, level=60):
        return [(r["id"], r["status"], r["todo"]) for r in raids.suits(REF, list(mons), job, level)]

    def test_an_attack_needs_the_type_the_side_and_the_strength(self):
        rows = self.suits(self.FIRE, mon(1, "Typhlosion", moves=["Eruption"]), mon(2, "Typhlosion", nature="Adamant", moves=["Flare Blitz"]),
                          mon(3, "Sentret", moves=["Flamethrower"]), mon(4, "Chandelure", moves=["Shadow Ball"]), mon(5, "Chandelure", moves=["Flamethrower"], level=50))
        self.assertEqual(rows, [(1, "ready", []), (5, "work", [["level", 60, 50]])])

    def test_training_it_can_be_enough(self):
        self.assertEqual(self.suits(self.FIRE, mon(1, "Ponyta", nature="Hardy", moves=["Flamethrower"], evs=[0] * 6)), [(1, "work", [["train", "spa"]])])

    def test_helpers(self):
        job = {"job": "Tailwind", "use": ["Tailwind"]}
        rows = self.suits(job, mon(1, "Pidgeot", moves=["Tailwind"]), mon(2, "Whimsicott", moves=["Tailwind"], ability="Prankster"), mon(3, "Snorlax"))
        self.assertEqual([r[0] for r in rows], [2, 1])
        self.assertEqual(self.suits({"job": "Haze", "use": ["Haze"], "no": "Prankster"}, mon(1, "Murkrow", moves=["Haze"], ability="Prankster")), [])
        self.assertEqual(self.suits({"job": "Sun", "use": ["Sunny Day"], "has": "Drought"}, mon(1, "Ninetales", ability="Drought")), [(1, "ready", [])])

    def test_the_six_are_different_and_gifts_stay_home(self):
        guide = [{"name": "X", "strategy": "Y", "stars": 3, "own": 1, "event": True, "turns": [], "positions": [[[self.FIRE], [self.FIRE]]]}]
        mons = [mon(1, "Typhlosion", moves=["Eruption"], account_id=2, ot="Alt", ivs=[15] * 6), mon(2, "Chandelure", moves=["Flamethrower"], ot="Alt"),
                mon(3, "Chandelure", moves=["Flamethrower"], ot="Alt"), mon(4, "Ninetales", moves=["Flamethrower"], nature="Hardy")]
        t = raids.board(REF, guide, mons, [ME, ALT], who=1)[0]["teams"][0]
        self.assertEqual((sorted(p["use"] for p in t["places"])[1:], t["own"]), ([4], 1))
        self.assertNotIn(1, [p["use"] for p in t["places"]])


class Items(unittest.TestCase):
    """No two of the six can hold the same item, and attackers get what adds damage."""
    FIRE = {"job": "Special Fire attack", "attack": ["Fire"], "side": "spa"}

    def held(self, slots, *mons, event=True, stars=3):
        guide = [{"name": "X", "strategy": "Y", "stars": stars, "own": 1, "event": event, "turns": [], "positions": [[[b] if isinstance(b, dict) else b for b in slots]]}]
        places = raids.board(REF, guide, list(mons), [ME])[0]["teams"][0]["places"]
        return {p["use"]: (p["item"], p["instead"]) for p in places}

    def test_six_fire_attackers_all_get_damage(self):
        names = ("Typhlosion", "Chandelure", "Ninetales", "Charizard", "Magmortar", "Volcarona")
        items = [i for i, _ in self.held([self.FIRE] * 6, *(mon(k, n, moves=["Fire Blast"]) for k, n in enumerate(names, 1))).values()]
        self.assertEqual(set(items), {"Choice Specs", "Fire Gem", "Life Orb", "Charcoal", "Flame Plate", "Expert Belt"})

    def test_the_strongest_gets_the_most(self):
        held = self.held([self.FIRE] * 2, mon(1, "Ninetales", moves=["Flamethrower"]), mon(2, "Chandelure", moves=["Overheat"]))
        self.assertEqual(held, {1: ("Fire Gem", None), 2: ("Choice Specs", None)})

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
        guide = [{"name": "X", "strategy": "Y", "stars": 5, "turns": [], "positions": [[slot]]}]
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

    def test_every_suggestion_has_a_picture(self):
        every = {i for kind in raids.PLATES for side in ("atk", "spa") for i, _ in raids.boosts(side, kind)} | {*raids.HELPERS, "Light Clay", "Choice Scarf"}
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
        guide = [{"name": "X", "strategy": "Y", "stars": 5, "positions": [[[NIDO], [FAKE]]], "turns": []}]
        mons = [mon(1, "Nidoking", moves=["Earth Power"], ability="Sheer Force", ot="Alt"), mon(2, "Infernape", moves=["Fake Tears"], ot="Alt")]
        t = raids.board(REF, guide, mons, [ME, ALT])[0]["teams"][0]
        self.assertEqual((t["who"], t["own"]), (2, 2))
        self.assertEqual(raids.board(REF, guide, mons, [ME, ALT], who=1)[0]["teams"][0]["own"], 0)
        self.assertEqual(raids.board(REF, guide, mons)[0]["teams"][0]["who"], None)

    def test_four_characters_go_in_together(self):
        people = [{"id": i, "ot": "OT%d" % i, "login": i} for i in range(1, 6)]
        guide = [{"name": "X", "strategy": "Y", "stars": 5, "positions": [[[NIDO], [FAKE]]] * 4, "turns": []}]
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

    def test_the_players_own_choice_counts(self):
        guide = [{"name": "X", "strategy": "Y", "stars": 5, "positions": [[[NIDO]]], "turns": []}]
        mons = [mon(1, "Nidoking", moves=["Earth Power"], ability="Sheer Force"), mon(2, "Nidoking", nature="Bold", moves=["Earth Power"], ability="Sheer Force")]
        place = raids.board(REF, guide, mons, [ME], {"X|Y|0|0": 2})[0]["teams"][0]["places"][0]
        self.assertEqual((place["use"], next(c["status"] for c in place["found"] if c["id"] == 2)), (2, "picked"))


if __name__ == "__main__":
    unittest.main()
