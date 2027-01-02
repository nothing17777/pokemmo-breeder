import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import pictures

BLACK, PLATINUM = b"POKEMON B\0\0\0IRBO", b"POKEMON PL\0\0CPUE"


class Finding(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.top = Path(d.name).resolve()
        self.home = self.top / "PokeMMO"
        (self.home / "config").mkdir(parents=True)
        (self.home / "roms").mkdir()
        p = mock.patch.object(pictures, "folders", lambda: [self.home])
        p.start()
        self.addCleanup(p.stop)

    def rom(self, path, head=BLACK):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(head)
        return path

    def settings(self, *lines, code="utf-8"):
        (self.home / "config/main.properties").write_bytes("\r\n".join(("#PokeMMO", "client.ui.string.lang=en", *lines, "")).encode(code))

    def java(self, path):
        return str(path).replace("\\", "\\\\").replace(":", "\\:")

    def test_in_the_games_own_folder(self):
        self.assertIsNone(pictures.find())
        f = self.rom(self.home / "roms/2.nds")
        self.assertEqual(pictures.find(), f)
        self.settings("client.roms.nds2=" + self.java(self.rom(self.top / "else/b.nds")))
        self.assertEqual(pictures.find(), f)          # that one first, as before

    def test_where_the_player_picked_it(self):
        other, f = self.rom(self.top / "My games/Platinum.nds", PLATINUM), self.rom(self.top / "My games/Pokémon Black.nds")
        self.settings("client.roms.nds=" + self.java(other), "client.roms.nds2=" + self.java(f), "client.roms.nds3=", "client.roms.nds4=" + self.java(self.top / "gone.nds"))
        self.assertEqual(pictures.find(), f)
        self.settings("client.roms.nds2=" + self.java(f).replace("é", "\\u00E9"), code="ascii")
        self.assertEqual(pictures.find(), f)
        self.settings("client.roms.nds2=" + self.java(f), code="latin-1")
        self.assertEqual(pictures.find(), f)

    def test_reads_how_windows_paths_are_written(self):
        self.settings(r"client.roms.nds2=C\:/Folder/Game.nds", r"client.roms.nds3=D\:\\My games\\Black.nds", "client.roms.em=E.gba", "client.roms.nds4=")
        found = [str(p).replace("\\", "/") for p in pictures.chosen(self.home)]
        self.assertEqual(len(found), 2)
        for path, end in zip(found, ("C:/Folder/Game.nds", "D:/My games/Black.nds")):
            self.assertTrue(path.endswith(end), path)

    def test_nothing_to_find_is_fine(self):
        self.settings("client.roms.nds2=" + self.java(self.top / "gone.nds"), "client.roms.nds3=" + self.java(self.top), "client.roms.nds4=a\\u0000b")
        self.assertIsNone(pictures.find())

    def test_only_the_settings_are_opened(self):
        (self.home / "config/savedcredentials.properties").write_text("client.roms.nds2=/secret.nds")
        opened, read = [], Path.read_bytes
        self.settings()
        with mock.patch.object(Path, "read_bytes", lambda p: opened.append(p.name) or read(p)):
            pictures.find()
        self.assertEqual(opened, ["main.properties"])

    def test_the_games_own_icons_when_the_rom_is_elsewhere(self):
        (self.home / "data").mkdir()
        with zipfile.ZipFile(self.home / "data/resources.zip", "w") as z:
            z.writestr("sprites/itemicons/1423.png", b"picture")
        f = self.rom(self.top / "a/b/Black.nds")
        with mock.patch.object(pictures, "OUT", self.top / "out"), mock.patch.object(pictures, "ITEMS", {}), \
                mock.patch.object(pictures, "file_at"), mock.patch.object(pictures, "unpack"):
            pictures.items(f)
        self.assertEqual((self.top / "out/item-assault-gear.png").read_bytes(), b"picture")


if __name__ == "__main__":
    unittest.main()
