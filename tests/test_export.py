import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import export
from app.reference import Reference
from app.store import Store

REF = Reference()


def mon(uid="1", **k):
    return dict({"object_id": uid, "species_name": "Lucario", "gender": 0, "level": 80, "nature_name": "Mild", "ability_name": "Justified", "hidden_ability": True,
                 "ivs": "31/23/26/31/6/26", "evs": "6/0/0/252/0/252", "ot": "Ann", "alpha": True, "shiny": False, "secret_shiny": False,
                 "moves": [{"move_name": "Aura Sphere"}, {"move_name": "Hi Jump Kick"}]}, **k)


class Export(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def zip(self, data, name="data/monsters.json"):
        path = Path(self.dir.name) / "dump.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("info/monsters.json", "[]")
            z.writestr(name, data if isinstance(data, str) else json.dumps(data))
        return path

    def test_reads_every_list_once(self):
        box = [mon("1"), mon("2", gender=1, ot="Bob")]
        r = export.read(self.zip({"pc": box, "accountPC": box, "battleBox": {"Battle Box #1": [mon("2"), mon("3", species_name="Ditto", gender=-1)]}, "party": [mon("4")]}), REF)
        self.assertEqual(([d["uid"] for d in r["found"]], r["names"], r["skipped"]), (["1", "2", "3", "4"], [("Ann", 3), ("Bob", 1)], []))
        self.assertEqual([d["gender"] for d in r["found"]], ["M", "F", "N", "M"])
        d = r["found"][0]
        self.assertEqual((d["ivs"], d["evs"], d["moves"], d["ability"], d["hidden"], d["alpha"]),
                         ([31, 23, 26, 31, 6, 26], [6, 0, 0, 252, 0, 252], ["Aura Sphere", "High Jump Kick"], "Justified", True, True))

    def test_one_it_cannot_read_is_named_not_lost(self):
        r = export.read(self.zip({"pc": [mon("1"), mon("2", species_name="Newmon"), mon("3", ivs="1/2")]}), REF)
        self.assertEqual((len(r["found"]), r["skipped"]), (1, ["Newmon", "Lucario"]))

    def test_a_game_in_another_language_reads_the_same(self):
        ids = dict(species_id=448, nature_string_id=180016, ability_id=154)
        moves = [{"move_id": 396, "move_name": "Aurasphäre"}, {"move_id": 136, "move_name": "Turmkick"}, {"move_id": 883, "move_name": "Schneelandschaft"}]
        foreign = mon(species_name="路卡利欧", nature_name="Mild (de)", ability_name="Redlichkeit", moves=moves, **ids)
        r = export.read(self.zip({"pc": [foreign]}), REF)
        self.assertEqual(r["skipped"], [])
        d = r["found"][0]
        self.assertEqual([d[k] for k in ("species", "nature", "ability", "moves")], ["Lucario", "Mild", "Justified", ["Aura Sphere", "High Jump Kick", "Snowscape"]])

    def test_a_mod_that_adds_to_the_names_reads_the_same(self):
        r = export.read(self.zip({"pc": [mon(nature_name="Jolly [+Spe|-SpA]", nature_string_id=180013), mon("2", nature_name="Hardy [-]", nature_string_id=180000)]}), REF)
        self.assertEqual(([d["nature"] for d in r["found"]], r["skipped"]), (["Jolly", "Hardy"], []))

    def test_one_it_cannot_read_counts_once(self):
        bad = mon("9", species_name="Newmon")
        r = export.read(self.zip({"pc": [bad], "accountPC": [bad]}), REF)
        self.assertEqual((r["found"], r["skipped"]), ([], ["Newmon"]))

    def test_wrong_files_are_explained(self):
        junk = Path(self.dir.name) / "x.zip"
        junk.write_bytes(b"not a zip")
        for path in (junk, self.zip("{", "data/monsters.json"), self.zip({}, "other.json"), self.zip([1])):
            with self.assertRaises(export.ExportError):
                export.read(path, REF)

    def test_finds_the_newest_export_and_opens_its_folder(self):
        one, two = Path(self.dir.name) / "one", Path(self.dir.name) / "two"
        with mock.patch.object(export.game, "folders", lambda: [one, two]), mock.patch.object(export.subprocess, "Popen") as run:
            self.assertRaises(export.ExportError, export.show)
            one.mkdir()
            self.assertIsNone(export.ready())
            self.assertFalse(export.show())           # PokeMMO is there, the file isn't yet
            self.assertIn("one", str(run.call_args[0][0]))
            for d, t in ((one, 100), (two, 200)):
                file = d / "dump" / "resources" / "dump.zip"
                file.parent.mkdir(parents=True)
                file.write_bytes(b"x")
                os.utime(file, (t, t))
            self.assertEqual(export.ready(), (file, 200))
            self.assertTrue(export.show())
            self.assertIn("two", str(run.call_args[0][0]))

    def test_importing_again_updates_and_keeps_the_players_marks(self):
        s = Store(Path(self.dir.name) / "l.db", REF)
        a, b = s.save_account("A"), s.save_account("B")
        found = export.read(self.zip({"pc": [mon("1"), mon("2")]}), REF)["found"]
        s.save_export(a, found, "Ann")
        old = s.pokemon()[0]
        s.save_pokemon(dict(old, keep=True, raider="special", note="mine"), old["id"])
        s.save_export(b, [dict(found[0], id=old["id"], level=100)], "Zed")
        now = s.pokemon()
        self.assertEqual(len(now), 2)
        self.assertEqual([now[0][k] for k in ("level", "keep", "raider", "note", "ot", "uid", "account_id")], [100, True, "special", "mine", "Ann", "1", b])
        self.assertEqual([x["ot"] for x in s.accounts()], ["Ann", "Zed"])
        s.save_export(a, [], gone=[old["id"], now[1]["id"]])      # the first one is on B now, so A can't remove it
        self.assertEqual([p["id"] for p in s.pokemon()], [old["id"]])
        s.save_export(a, found[1:])                      # nothing said about the name
        s.save_export(b, [], "")                  # not sure
        self.assertEqual([x["ot"] for x in s.accounts()], ["Ann", None])
        with self.assertRaises(ValueError):       # all or nothing
            s.save_export(a, [found[1], dict(found[0], id=999)])
        self.assertEqual(len(s.pokemon()), 2)

    def test_a_hatched_baby_gets_its_owners_name(self):
        s = Store(Path(self.dir.name) / "l.db", REF)
        a = s.save_account("A")
        s.save_export(a, export.read(self.zip({"pc": [mon("1"), mon("2")]}), REF)["found"], "Ann")
        i = s.save_pokemon({"account_id": a, "species": "Riolu", "gender": "M", "ivs": [31] * 6}, consumes=[p["id"] for p in s.pokemon()])
        self.assertEqual([(p["id"], p["ot"]) for p in s.pokemon()], [(i, "Ann")])


if __name__ == "__main__":
    unittest.main()
