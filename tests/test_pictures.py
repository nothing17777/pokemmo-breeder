import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import pictures
from app.reference import Reference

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



class Costumes(unittest.TestCase):
    """A made-up costume file and Pokemon, built the way the game does."""

    def garment(self, colour, x, y):
        cells = struct.pack("<HhhHHH", 1, 0, 0, 8, 8, 0)
        spots = struct.pack("<9fB", x, y, 256, 0, 0, 256, 0, 1, 1, 255)
        pal, tiles = struct.pack("<2H", 0, colour), b"\x11" * 32
        a = 46
        head = b"HATC" + struct.pack("<2H8I", 3, 1, a, 4, a + 4, 32, a + 36, 12, a + 48, 37) + struct.pack("<hHH", 0, 1, 4)
        self.assertEqual(len(head), a)
        return head + pal + tiles + cells + spots

    def file(self, version, *pieces, hidden=()):
        text = lambda s: struct.pack("<H", len(s)) + s.encode()
        many = lambda v: struct.pack("<I", len(v)) + b"".join(struct.pack("<I", x) for x in v)
        out = b"HATC" + struct.pack("<4I", version, 4, 0, 2) + text("") + text("shiny:true") + b"\3" + many(hidden) + (many([0, 1]) if version > 4 else b"") + struct.pack("<2I", 0, len(pieces))
        for on, depth, looks, others in pieces:
            out += text("piece") + struct.pack("<I", len(looks))
            for look, g in looks.items():
                out += struct.pack("<Iiii4fiI", look, on, 0, 0, 0, 1, 1, depth, -1, len(g)) + g + struct.pack("<I", len(others))
                for cell, o in others.items():
                    out += struct.pack("<IiI", cell, -1, len(o)) + o
        return out

    def draw(self, d, shiny=0, parts=None):
        parts = parts or [(7, {(0, -1): b"head"}), (9, {(0, -1): b"body", (20, -1): b"tail"})]
        with mock.patch.object(pictures, "body", lambda *a: parts):
            grid = pictures.dressed([], 4, d, shiny)
        return lambda x, y: bytes(grid[y + 144][x + 96])

    def test_clothes_go_between_the_parts(self):
        red, blue = b"\xff\0\0\xff", b"\0\0\xff\xff"
        g = self.garment
        for version in (4, 5):
            at = self.draw(self.file(version, (1, 1, {0: g(31, 0, -8), 1: g(31 << 10, 0, -8)}, {})))
            self.assertEqual((at(0, -1), at(1, -1), at(20, -1)), (b"head", red, b"tail"))        # over the body, under the head
        both = self.file(4, (1, 1, {0: g(31, 0, -8), 1: g(31 << 10, 0, -8)}, {}))
        self.assertEqual(self.draw(both, 1)(1, -1), blue)
        self.assertEqual(self.draw(self.file(4, (1, 1, {0: g(31, 0, -8)}, {})), 1)(1, -1), red)       # the same on a shiny
        self.assertEqual(self.draw(self.file(4, hidden=[0]))(0, -1), b"body")
        self.assertEqual(self.draw(self.file(4, (1, 1, {0: g(31, 0, -8)}, {9: g(31 << 10, 50, 0)})))(1, -1), blue)      # made for how that part is drawn now
        self.assertEqual(self.draw(self.file(4, (1, 1, {0: g(31, 32767, 0)}, {})))(1, -1), b"\0" * 4)

    def test_a_file_it_cant_read_is_left_out(self):
        with tempfile.TemporaryDirectory() as d:
            own = Path(d) / "resources.zip"
            with zipfile.ZipFile(own, "w") as z:
                z.writestr("costumes/2000-4.costume", b"HATCsomething new")
                z.writestr("costumes/2001-5.costume", self.file(4))
                z.writestr("costumes/2003-399.costume", self.file(4))         # not given out yet
            (Path(d) / "rom").write_bytes(b"")
            with mock.patch.multiple(pictures, OUT=Path(d) / "out", resources=lambda rom: own, file_at=lambda *a: b"", unpack=lambda d: [], body=lambda *a: [(0, {(0, 0): b"1234"})]), mock.patch("sys.stderr"):
                pictures.costumes(Path(d) / "rom")
            self.assertEqual(sorted(p.name for p in (Path(d) / "out").iterdir()), ["5-costume-shiny.png", "5-costume.png"])

    def test_the_ones_with_a_costume(self):
        self.assertEqual(sorted(s["id"] for s in Reference().species.values() if s.get("costume")), sorted(pictures.COSTUMED))


if __name__ == "__main__":
    unittest.main()
