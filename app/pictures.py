"""Makes the Pokemon pictures from the player's own game file.

    python3 -m app.pictures [path to a Pokemon Black/White .nds]

Reads the file PokeMMO already keeps on this computer and never changes it.
Writes web/pokemon/<number>.png and colours.json (each one's main hue and
saturation). Nothing is downloaded.
"""
import colorsys
import json
import os
import struct
import sys
import zlib
from pathlib import Path

from .places import PICTURES as OUT

ROMS = [Path.home() / "Library/Application Support/com.pokeemu.macos/pokemmo-client-live/roms"] + [
    Path(os.environ[k]) / p for k, p in (("PROGRAMFILES", "PokeMMO/roms"), ("PROGRAMFILES(X86)", "PokeMMO/roms"), ("LOCALAPPDATA", "PokeMMO/roms"),
                                         ("LOCALAPPDATA", "Programs/PokeMMO/roms"), ("SYSTEMDRIVE", "/PokeMMO/roms")) if os.environ.get(k)]
SPRITES = (0, 0, 4)              # a/0/0/4: 20 files for every Pokemon
u16 = lambda b, o: struct.unpack_from("<H", b, o)[0]
u32 = lambda b, o: struct.unpack_from("<I", b, o)[0]


def lz11(d):
    if d[0] != 0x11:
        return d
    size, i, out = u32(d, 0) >> 8, 4, bytearray()
    while len(out) < size:
        flags = d[i]
        i += 1
        for bit in range(7, -1, -1):
            if len(out) >= size:
                break
            if not flags >> bit & 1:
                out.append(d[i])
                i += 1
                continue
            kind = d[i] >> 4
            if kind == 0:
                n = ((d[i] & 15) << 4 | d[i + 1] >> 4) + 0x11
                i += 1
            elif kind == 1:
                n = ((d[i] & 15) << 12 | d[i + 1] << 4 | d[i + 2] >> 4) + 0x111
                i += 2
            else:
                n = kind + 1
            back = ((d[i] & 15) << 8 | d[i + 1]) + 1
            i += 2
            for _ in range(n):
                out.append(out[-back])
    return bytes(out)


def file_at(rom, path):
    """The bytes of a file like a/0/0/4 inside the cartridge."""
    names, fat = u32(rom, 0x40), u32(rom, 0x48)

    def folder(id):
        at, first = names + u32(rom, names + (id & 0xFFF) * 8), u16(rom, names + (id & 0xFFF) * 8 + 4)
        out = {}
        while rom[at]:
            n, sub = rom[at] & 127, rom[at] & 128
            name = bytes(rom[at + 1:at + 1 + n]).decode("ascii", "replace")
            at += 1 + n
            if sub:
                out[name] = u16(rom, at)
                at += 2
            else:
                out[name] = first
                first += 1
        return out
    here = folder(0)["a"]
    for p in path[:-1]:
        here = folder(here)[str(p)]
    n = folder(here)[str(path[-1])]
    return rom[u32(rom, fat + 8 * n):u32(rom, fat + 8 * n + 4)]


def unpack(narc):
    """The list of files inside a NARC archive."""
    at = 16
    count = u16(narc, at + 8)
    spans = [(u32(narc, at + 12 + 8 * i), u32(narc, at + 16 + 8 * i)) for i in range(count)]
    at += u32(narc, at + 4)
    at += u32(narc, at + 4) + 8
    return [bytes(narc[at + a:at + b]) for a, b in spans]


def block(d, tag):
    at = d.index(tag)
    return d[at:at + u32(d, at + 4)]


def picture(tiles, palette):
    """-> 96 rows of 96 RGBA pixels. The image is stored as four rectangles, one after another."""
    char, pal = block(lz11(tiles), b"RAHC"), block(lz11(palette), b"TTLP")
    data, colours = char[8 + u32(char, 28):], pal[8 + u32(pal, 20):]
    rgba = []
    for i in range(16):
        c = u16(colours, 2 * i)
        rgba.append(bytes([(c >> s & 31) * 255 // 31 for s in (0, 5, 10)] + [255 if i else 0]))
    grid, t = [[rgba[0]] * 96 for _ in range(96)], 0
    for x0, y0, w, h in ((0, 0, 8, 8), (64, 0, 4, 4), (64, 32, 4, 4), (0, 64, 8, 4), (64, 64, 4, 4)):
        for ty in range(h):
            for tx in range(w):
                for k in range(64):
                    v = data[t * 32 + k // 2] >> (4 * (k & 1)) & 15
                    grid[y0 + ty * 8 + k // 8][x0 + tx * 8 + k % 8] = rgba[v]
                t += 1
    return grid


def png(grid):
    raw = b"".join(b"\0" + b"".join(row) for row in grid)
    part = lambda tag, d: struct.pack(">I", len(d)) + tag + d + struct.pack(">I", zlib.crc32(tag + d))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", len(grid[0]), len(grid), 8, 6, 0, 0, 0))
            + part(b"IDAT", zlib.compress(raw, 9)) + part(b"IEND", b""))


def trim(grid):
    """Cut the empty border, on a square canvas that enlarges cleanly. The feet stay on the bottom edge."""
    ys = [y for y in range(96) if any(p[3] for p in grid[y])]
    xs = [x for x in range(96) if any(grid[y][x][3] for y in ys)]
    w, h = xs[-1] - xs[0] + 1, ys[-1] - ys[0] + 1
    side = next(s for s in (48, 72, 96) if s >= max(w, h))
    left, none = xs[0] - (side - w) // 2, b"\0\0\0\0"
    top = ys[-1] + 1 - side
    return [[grid[y][x] if 0 <= x < 96 and 0 <= y < 96 else none for x in range(left, left + side)] for y in range(top, top + side)]


def colour(grid):
    """The hue most of it is painted in, 0-360, and how strong that colour is, 0-100."""
    votes = {}
    for row in grid:
        for p in row:
            if p[3]:
                h, s, v = colorsys.rgb_to_hsv(p[0] / 255, p[1] / 255, p[2] / 255)
                votes.setdefault(int(h * 24) % 24, []).append((s * v, h, s))
    best = max(votes.values(), key=lambda g: sum(w for w, _, _ in g))
    weight = sum(w for w, _, _ in best) or 1
    return [round(360 * sum(w * h for w, h, _ in best) / weight), round(100 * sum(w * s for w, _, s in best) / weight)]


def find():
    for f in (f for d in ROMS for f in sorted(d.glob("*.nds"))):
        with open(f, "rb") as fh:
            if fh.read(16)[12:15] in (b"IRB", b"IRA"):       # Black, White
                return f
    return None


def make(rom=None):
    rom = rom or find()
    if not rom:
        raise SystemExit("No Pokemon Black or White file found in %s" % ROMS[0])
    files = unpack(file_at(memoryview(Path(rom).read_bytes()), SPRITES))
    OUT.mkdir(parents=True, exist_ok=True)
    colours = {}
    for n in range(1, 650):
        male, female, palette = files[20 * n], files[20 * n + 1], files[20 * n + 18]
        grid = picture(male or female, palette)
        colours[n] = colour(grid)
        (OUT / ("%d.png" % n)).write_bytes(png(trim(grid)))
        (OUT / ("%d-shiny.png" % n)).write_bytes(png(trim(picture(male or female, files[20 * n + 19]))))
    (OUT / "colours.json").write_text(json.dumps(colours, separators=(",", ":")))
    return OUT


def once():
    """Make them if this player has the game file and hasn't got them yet."""
    try:
        if not ((OUT / "colours.json").exists() and (OUT / "649-shiny.png").exists()) and find():
            make()
    except Exception as e:          # they're only decoration
        print("no pictures:", repr(e), file=sys.stderr)


if __name__ == "__main__":
    print("Pictures written to", make(sys.argv[1] if len(sys.argv) > 1 else None))
