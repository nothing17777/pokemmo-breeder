import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import game


class Finding(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.top = Path(d.name).resolve()
        self.home = self.top / "Games" / "stuff" / "PokeMMO"
        (self.home / "roms").mkdir(parents=True)
        (self.home / "PokeMMO.exe").write_bytes(b"")
        self.use(USUAL=[], _found=[], _last=[None], running=lambda: [], installed=lambda: [], shortcuts=lambda: [], roots=lambda: [])

    def use(self, **k):
        for name, v in k.items():
            p = mock.patch.object(game, name, v)
            p.start()
            self.addCleanup(p.stop)

    def test_from_the_running_game(self):
        self.use(running=lambda: ["/bin/sh", str(self.home / "PokeMMO.exe")])
        self.assertEqual(game.folders(), [self.home])

    def test_from_the_java_that_runs_it(self):
        self.use(running=lambda: [str(self.home / "jre" / "bin" / "javaw.exe")])
        self.assertEqual(game.folders(), [self.home])

    def test_from_a_shortcut_or_the_installed_programs(self):
        self.use(shortcuts=lambda: [self.home / "PokeMMO.exe"])
        self.assertEqual(game.folders(), [self.home])
        self.use(_found=[], _last=[None], shortcuts=lambda: [], installed=lambda: [self.home])
        self.assertEqual(game.folders(), [self.home])

    def test_by_looking_for_the_folder(self):
        (self.top / "PokeMMO guides").mkdir()        # only the name fits
        self.use(roots=lambda: [self.top / "gone", self.top])
        self.assertEqual(game.folders(), [self.home])

    def test_looks_through_folders_only_now_and_then(self):
        tops = mock.Mock(return_value=[])
        self.use(roots=tops)
        self.assertEqual((game.folders(), game.folders(), tops.call_count), ([], [], 1))
        self.use(running=lambda: [str(self.home / "PokeMMO.exe")])      # opening the game is noticed straight away
        self.assertEqual(game.folders(), [self.home])

    def test_gives_up_in_time(self):
        self.assertEqual(list(game.look([self.top], longest=-1)), [])

    def test_reads_a_shortcut(self):
        path = "D:\\My Games\\PokeMMO\\PokeMMO.exe"
        junk = b"L\0\0\0\x01\x14\x02\0"
        for link in (junk + path.encode() + b"\0", junk + path.encode("utf-16-le") + b"\0\0", junk + b"\x01" + path.encode("utf-16-le") + b"\0\0"):
            self.assertEqual(game.target(link), path)
        self.assertIsNone(game.target(junk + b"C:\\Windows\\notepad.exe\0"))


class ThisComputer(unittest.TestCase):
    def test_sees_running_programs_and_looks_without_errors(self):
        self.assertIn("python", " ".join(game.running()).lower())
        list(game.installed()), list(game.shortcuts()), list(game.look(game.roots(), 1))


if __name__ == "__main__":
    unittest.main()
