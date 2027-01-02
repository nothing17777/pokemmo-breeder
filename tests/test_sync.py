"""The list updating itself after each export, whatever happened in the game in between."""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import sync
from app.reference import Reference
from app.store import Store
from tests.test_export import mon

REF = Reference()


def one(uid, species="Lucario", hatched=False, **k):
    return mon(str(uid), species_name=species, capture_data={"is_hatched": hatched}, **k)


class Auto(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        self.store = Store(self.home / "l.db", REF)
        self.a, self.b = self.store.save_account("A"), self.store.save_account("B")
        self.store.set_ot(self.a, "Ann")
        self.store.set_ot(self.b, "Bob")
        self.sync, self.when = sync.Sync(self.store, REF), 1000
        p = mock.patch.object(sync.game, "folders", lambda: [self.home])
        p.start()
        self.addCleanup(p.stop)
        self.sync.tick()             # nothing there yet
        self.first = [one(i) for i in range(1, 7)]
        self.others = [one(i, ot="Bob") for i in range(11, 17)]
        for account, mons in ((self.a, self.first), (self.b, self.others)):
            self.dump(mons)
            self.sync.answer(self.sync.status()["pending"]["key"], account)

    def dump(self, mons, raw=None):
        file = self.home / "dump/resources/dump.zip"
        file.parent.mkdir(parents=True, exist_ok=True)
        if raw is None:
            with zipfile.ZipFile(file, "w") as z:
                z.writestr("data/monsters.json", json.dumps({"pc": mons}))
        else:
            file.write_bytes(raw)
        self.when += 10
        os.utime(file, (self.when, self.when))
        for _ in range(2 if raw is None else 8):
            self.sync.tick()
        return self.store.updates()[0] if self.store.updates() else None

    def on(self, account):
        return sorted(int(p["uid"]) for p in self.store.pokemon() if p["account_id"] == account)

    def test_it_knows_whose_file_it_is(self):
        self.assertEqual((self.on(self.a), self.on(self.b)), ([1, 2, 3, 4, 5, 6], [11, 12, 13, 14, 15, 16]))
        u = self.dump(self.others + [one(20, ot="Bob"), one(21, "Riolu", True, ot="Bob"), one(22, ot="Stranger")])
        self.assertEqual((u["account_id"], u["caught"], u["hatched"], u["got"]), (self.b, ["Lucario"], ["Riolu"], ["Lucario"]))
        self.assertIsNone(self.sync.status()["pending"])

    def test_evolving_and_training_keep_the_players_marks(self):
        self.dump(self.first + [one(7, "Riolu", level=5)])
        old = next(p for p in self.store.pokemon() if p["uid"] == "7")
        self.store.save_pokemon(dict(old, keep=True, note="mine"), old["id"])
        u = self.dump([dict(self.first[0], level=81)] + self.first[1:] + [one(7, "Lucario", level=30)])
        now = next(p for p in self.store.pokemon() if p["uid"] == "7")
        self.assertEqual((u["evolved"], u["changed"]), ([["Riolu", "Lucario"]], 1))
        self.assertEqual((now["id"], now["species"], now["level"], now["keep"], now["note"]), (old["id"], "Lucario", 30, True, "mine"))

    def test_moving_to_another_character_works_in_either_order(self):
        u = self.dump(self.others + self.first[:1])            # the receiver's file first
        self.assertEqual((u["account_id"], u["moved"]), (self.b, [["Lucario", "A"]]))
        self.assertEqual(self.dump(self.first[1:])["gone"], [])
        u = self.dump(self.first[2:])                          # now the giver's first
        self.assertEqual((u["gone"], [p["uid"] for p in self.store.missing()]), (["Lucario"], ["2"]))
        u = self.dump(self.others + self.first[:2])
        self.assertEqual((u["moved"], self.store.missing(), self.on(self.b)[:2]), ([["Lucario", "A"]], [], [1, 2]))

    def test_gone_ones_leave_the_list_and_can_come_back(self):
        id = self.store.pokemon()[0]["id"]
        self.dump(self.first[1:])
        self.assertNotIn(id, [p["id"] for p in self.store.pokemon()])
        self.assertEqual(self.dump(self.first)["back"], ["Lucario"])
        self.dump(self.first[1:])
        self.store.settle_missing([id], still=True)            # in the Account Box: counts, and isn't asked about again
        self.assertEqual((self.dump(self.first[1:])["gone"], len(self.on(self.a))), ([], 6))
        self.dump(self.first[2:])
        self.store.settle_missing([p["id"] for p in self.store.missing()], still=False)
        self.assertEqual((self.on(self.a), self.store.missing()), ([1, 3, 4, 5, 6], []))

    def test_parents_of_a_new_baby_are_told_from_ones_that_just_left(self):
        pair = [one(7, gender=1), one(8, "Machamp", ability_name="Guts", hidden_ability=False), one(9, "Pikachu", ability_name="Static", hidden_ability=False)]
        self.dump(self.first + pair)
        u = self.dump(self.first + [one(30, "Riolu", True, level=1)])
        self.assertEqual((u["hatched"], sorted(u["bred"]), u["gone"]), (["Riolu"], ["Lucario", "Machamp"], ["Pikachu"]))

    def test_it_asks_when_it_cannot_tell(self):
        for mons in ([one(50)], self.first[:3] + self.others[:3], self.first[:2] + [one(i) for i in range(60, 70)]):
            n = len(self.store.updates())
            self.dump(mons)
            self.assertEqual((len(self.store.updates()), self.store.missing()), (n, []))
            self.sync.answer(self.sync.status()["pending"]["key"])            # skip
        self.dump([one(i, ot="Cid") for i in (80, 81)])
        self.sync.answer(self.sync.status()["pending"]["key"], name="C")
        c = self.store.accounts()[-1]
        self.assertEqual((c["name"], c["ot"], self.on(c["id"])), ("C", "Cid", [80, 81]))
        self.assertRaises(ValueError, self.sync.answer, "nothing")

    def test_two_unclear_files_in_a_row_are_both_kept(self):
        self.dump([one(50)])
        self.dump([one(51)])
        self.assertEqual([p["r"]["found"][0]["uid"] for p in self.sync.pending], ["50", "51"])

    def test_undo_puts_everything_back(self):
        was = self.store.pokemon()
        u = self.dump(self.first[2:] + self.others[:1] + [one(70)])
        self.assertNotEqual(self.store.pokemon(), was)
        self.store.undo_update(u["id"])
        self.assertEqual((self.store.pokemon(), self.store.missing()), (was, []))
        self.sync.tick()
        self.assertEqual(self.store.pokemon(), was)            # and it doesn't read the same file again
        self.assertRaises(ValueError, self.store.undo_update, u["id"])

    def test_bad_files_change_nothing(self):
        was = self.store.pokemon()
        self.dump(None, b"half a file")
        self.assertIn("isn't the game's export", self.sync.status()["error"])
        self.dump([])
        self.assertIn("no Pokémon in it", self.sync.status()["error"])
        u = self.dump(self.first[:5] + [dict(self.first[5], species_name="Newmon")])
        self.assertEqual((u["unread"], u["gone"], self.store.pokemon()), (1, [], was))
        self.assertIsNone(self.sync.status()["error"])

    def test_it_waits_while_the_import_window_is_open(self):
        n = len(self.store.updates())
        self.sync.hold()
        self.dump(self.first[1:])
        self.assertEqual(len(self.store.updates()), n)
        self.sync.held = 0
        self.sync.tick()          # the same twice, so it's finished
        self.sync.tick()
        self.assertEqual(len(self.store.updates()), n + 1)

    def test_hand_added_ones_are_matched_or_left_alone(self):
        for ivs in ([31, 23, 26, 31, 6, 26], [1] * 6):
            self.store.save_pokemon({"account_id": self.a, "species": "Riolu", "gender": "M", "nature": "Mild", "ivs": ivs, "keep": True})
        u = self.dump(self.first + [one(90)])
        self.assertEqual((u["caught"], u["gone"], u["evolved"]), ([], [], [["Riolu", "Lucario"]]))

    def test_an_old_list_is_copied_before_the_first_change(self):
        import sqlite3
        path = self.home / "old.db"
        c = sqlite3.connect(path)
        c.execute("CREATE TABLE pokemon (id INTEGER PRIMARY KEY, account_id INTEGER, species TEXT, ivs TEXT, moves TEXT DEFAULT '[]', hidden INTEGER DEFAULT 0, shiny INTEGER DEFAULT 0, alpha INTEGER DEFAULT 0, keep INTEGER DEFAULT 0)")
        c.commit()
        c.close()
        Store(path, REF)
        self.assertTrue((self.home / "old-before-auto-update.db").is_file())
        self.assertFalse((self.home / "l-before-auto-update.db").exists())


if __name__ == "__main__":
    unittest.main()
