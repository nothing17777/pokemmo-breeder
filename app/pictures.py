"""Makes the Pokemon pictures from the player's own game file.

    python3 -m app.pictures [path to a Pokemon Black/White .nds]

Reads the file PokeMMO already uses on this computer and never changes it.
Writes web/pokemon/<number>.png and colours.json (each one's main hue and
saturation), item-<name>.png for the held items raids use, and <number>-costume.png
for those with an event costume. Nothing is downloaded.
"""
import colorsys
import json
import os
import re
import struct
import sys
import zlib
import zipfile
from pathlib import Path

from .game import folders
from .places import PICTURES as OUT

COSTUMED = (4, 5, 6, 52, 53, 143, 147, 148, 149, 215, 234, 443, 444, 445, 446, 447, 448, 459, 460, 461)      # the ones with an event costume

SPRITES = (0, 0, 4)              # a/0/0/4: 20 files for every Pokemon
ICONS = (0, 2, 5)                # a/0/2/5: item icons. Below, which file is the drawing and which its colours
ITEMS = {"White Herb": (252, 253), "Choice Band": (263, 264), "Choice Scarf": (512, 513), "Choice Specs": (520, 521), "Life Orb": (498, 499),
         "Focus Sash": (659, 660), "Expert Belt": (496, 497), "Light Clay": (611, 612), "Flame Orb": (504, 505), "Toxic Orb": (502, 503), "Black Sludge": (510, 511), "Wide Lens": (490, 491),
         "Iron Ball": (613, 614), "Charcoal": (320, 321), "Mystic Water": (308, 309), "Poison Barb": (312, 313), "Leftovers": (291, 292),
         "Rocky Helmet": (918, 919), "Eviolite": (914, 915), "Eject Button": (932, 933), "Chesto Berry": (166, 167),
         "Lum Berry": (180, 181), "Sitrus Berry": (182, 183), "Figy Berry": (184, 185), "Mago Berry": (188, 189), "Aguav Berry": (190, 191),
         "Oran Berry": (176, 177), "Iapapa Berry": (192, 193), "Rindo Berry": (560, 561), "Yache Berry": (562, 563), "Chople Berry": (564, 565),
         "Charti Berry": (576, 577), "Kasib Berry": (578, 579), "Jaboca Berry": (592, 593), "Rowap Berry": (594, 595), "Mental Herb": (252, 262),
         "Muscle Band": (492, 493), "Wise Glasses": (494, 495), "Silver Powder": (267, 268), "Metal Coat": (289, 290), "Soft Sand": (297, 298), "Hard Stone": (299, 300), "Miracle Seed": (301, 302),
         "Black Glasses": (303, 304), "Black Belt": (305, 304), "Magnet": (306, 307), "Sharp Beak": (310, 311), "Never-Melt Ice": (314, 315),
         "Spell Tag": (316, 317), "Twisted Spoon": (318, 319), "Dragon Fang": (322, 323), "Silk Scarf": (324, 325),
         **{t + " Plate": (619, 620 + i) for i, t in enumerate(("Flame", "Splash", "Zap", "Meadow", "Icicle", "Fist", "Toxic", "Earth", "Sky", "Mind",
                                                                "Insect", "Stone", "Spooky", "Draco", "Dread", "Iron"))},
         **{t + " Gem": (934, 935 + i) for i, t in enumerate(("Fire", "Water", "Electric", "Grass", "Ice", "Fighting", "Poison", "Ground", "Flying",
                                                              "Psychic", "Bug", "Rock", "Ghost", "Dragon", "Dark", "Steel", "Normal"))}}
OWN_ITEMS = {"Assault Gear": 1423, "Pure Amulet": 1507, "Covert Mantle": 1508, "Loaded Dice": 1509, "Safety Goggles": 1510, "Type Policy": 1511}      # PokeMMO's own, in its resources.zip
icon_file = lambda name: OUT / ("item-%s.png" % name.lower().replace(" ", "-"))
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
    high, wide = len(grid), len(grid[0])
    ys = [y for y in range(high) if any(p[3] for p in grid[y])]
    xs = [x for x in range(wide) if any(grid[y][x][3] for y in ys)]
    w, h = xs[-1] - xs[0] + 1, ys[-1] - ys[0] + 1
    side = next(s for s in (48, 72, 96, 128, 192) if s >= max(w, h))
    left, none = xs[0] - (side - w) // 2, b"\0\0\0\0"
    top = ys[-1] + 1 - side
    return [[grid[y][x] if 0 <= x < wide and 0 <= y < high else none for x in range(left, left + side)] for y in range(top, top + side)]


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


def icon(tiles, palette):
    """An item's picture, 32 by 32, without its empty border."""
    char, pal = block(lz11(tiles), b"RAHC"), block(lz11(palette), b"TTLP")
    data, colours = char[8 + u32(char, 28):], pal[8 + u32(pal, 20):]
    rgba = [bytes([(u16(colours, 2 * i) >> s & 31) * 255 // 31 for s in (0, 5, 10)] + [255 if i else 0]) for i in range(16)]
    grid = [[rgba[data[(y // 8 * 4 + x // 8) * 32 + (y % 8 * 8 + x % 8) // 2] >> (4 * (x & 1)) & 15] for x in range(32)] for y in range(32)]
    ys = [y for y in range(32) if any(p[3] for p in grid[y])]
    xs = [x for x in range(32) if any(grid[y][x][3] for y in ys)]
    return [row[xs[0]:xs[-1] + 1] for row in grid[ys[0]:ys[-1] + 1]]


# How big a piece is, by its shape and size numbers.
PIECE = {(0, 0): (8, 8), (0, 1): (16, 16), (0, 2): (32, 32), (0, 3): (64, 64), (1, 0): (16, 8), (1, 1): (32, 8), (1, 2): (32, 16), (1, 3): (64, 32),
         (2, 0): (8, 16), (2, 1): (8, 32), (2, 2): (16, 32), (2, 3): (32, 64)}
paint = lambda colours, i: bytes([(u16(colours, 2 * i) >> s & 31) * 255 // 31 for s in (0, 5, 10)] + [255])


def body(files, n, shiny):
    """The parts a Pokemon moves in battle, as they stand when it starts -> [(which drawing, {(x, y): colour})], front one first.
    0, 0 is the ground under it."""
    sheet, cells, moves, pose = (lz11(files[20 * n + k]) for k in (2, 4, 5, 6))
    sheet, cells, moves, pose = block(sheet or lz11(files[20 * n + 3]), b"RAHC"), block(cells, b"KBEC"), block(moves, b"KNBA"), block(pose, b"KBCM")
    data, wide, colours = sheet[8 + u32(sheet, 28):], u16(sheet, 10), block(lz11(files[20 * n + 18 + shiny]), b"TTLP")
    colours = colours[8 + u32(colours, 20):]
    table, step = 8 + u32(cells, 12), 16 if u16(cells, 10) & 1 else 8
    pieces = table + u16(cells, 8) * step
    first, out = 8 + u32(pose, 12), []
    for e in range(u16(pose, first)):
        move, x, y = struct.unpack_from("<Hhh", pose, 8 + u32(pose, 16) + u32(pose, first + 4) + 8 * e)
        row = 8 + u32(moves, 12) + 16 * move
        at = 8 + u32(moves, 20) + u32(moves, 8 + u32(moves, 16) + u32(moves, row + 12))
        cell, kind = u16(moves, at), u16(moves, row + 4)
        if kind:          # moved as well. None of these start turned or resized
            dx, dy = struct.unpack_from("<hh", moves, at + (12 if kind == 1 else 4))
            x, y = x + dx, y + dy
        part = {}
        for k in reversed(range(u16(cells, table + step * cell))):
            a, b, tile = struct.unpack_from("<3H", cells, pieces + u32(cells, table + step * cell + 4) + 6 * k)
            w, h = PIECE[a >> 14, b >> 14]
            left, top = (b & 511) - (512 if b & 256 else 0), (a & 255) - (256 if a & 128 else 0)
            if a & 0x300 == 0x300:        # room to turn around in: twice the size, with the drawing in the middle
                left, top = left + w // 2, top + h // 2
            tile &= 1023
            for py in range(h):
                for px in range(w):
                    i = (tile // wide * 8 + py) * wide * 8 + tile % wide * 8 + px
                    v = data[i // 2] >> 4 * (i & 1) & 15 if i // 2 < len(data) else 0
                    if v:
                        part[x + left + (w - 1 - px if not a & 256 and b & 0x1000 else px), y + top + (h - 1 - py if not a & 256 and b & 0x2000 else py)] = paint(colours, v)
        out.append((cell, part))
    return out


def garment(d, at=None):
    """One piece of clothing -> (where it is when the battle starts, {(x, y): colour}). A drawing for another moment borrows the place."""
    pal, _, tiles, size, cells, _, spots, n = struct.unpack_from("<8I", d, 8)
    _, wide, bits = struct.unpack_from("<hHH", d, 40)
    at, part = at or struct.unpack_from("<2f", d, spots), {}
    for k in range(u16(d, cells)):
        left, top, w, h, tile = struct.unpack_from("<hhHHH", d, cells + 2 + 10 * k)
        for py in range(h):
            for px in range(w):
                i = (tile + py // 8 * wide + px // 8) * 64 + py % 8 * 8 + px % 8
                j = tiles + i * bits // 8
                v = 0 if j >= tiles + size else d[j] if bits == 8 else d[j] >> 4 * (i & 1) & 15
                if v:
                    part[int(at[0]) + left + px, int(at[1]) + top + py] = paint(d[pal:], v)
    return at, part


def wardrobe(d):
    """A .costume file, seen from the front -> (parts of the Pokemon it covers up, [{normal or shiny: (part it's on, depth, drawing, {part's drawing: other drawing})}])."""
    at = 4

    def take(f):
        nonlocal at
        v = struct.unpack_from("<" + f, d, at)
        at += struct.calcsize("<" + f)
        return v[0] if len(v) == 1 else v

    def raw(n):
        nonlocal at
        at += n
        return bytes(d[at - n:at])
    version, _, _ = take("3I")
    looks = [raw(take("H")).decode() for _ in range(take("I"))]
    take("B")
    hidden = [take("I") for _ in range(take("I"))]
    if version > 4:
        raw(4 * take("I"))
    take("I")
    pieces = []
    for _ in range(take("I")):
        raw(take("H"))
        piece = {}
        for _ in range(take("I")):
            look, on, _, _, _, _, _, depth, _, size = take("Iiii4fiI")
            main, others = raw(size), {}
            for _ in range(take("I")):
                cell, _, size = take("IiI")
                others[cell] = raw(size)
            piece[looks[look]] = on, depth, main, others
        pieces.append(piece)
    return hidden, pieces


def dressed(files, n, costume, shiny):
    """-> the Pokemon in its costume, as rows of pixels."""
    hidden, pieces = wardrobe(costume)
    parts = body(files, n, shiny)
    layers = [(i + .5, 0, part) for i, (_, part) in enumerate(parts) if i not in hidden]
    for k, piece in enumerate(pieces):
        on, depth, main, others = piece.get("shiny:true" if shiny else "") or piece[""]
        at, part = garment(main)
        if 0 <= on < len(parts) and parts[on][0] in others:
            _, part = garment(others[parts[on][0]], at)
        if at[0] < 1000:          # further out is the game's way to say not yet
            layers.append((depth, -k, part))
    whole = {}
    for _, _, part in sorted(layers, key=lambda l: (-l[0], l[1])):        # the furthest back first
        whole.update(part)
    return [[whole.get((x, y), b"\0\0\0\0") for x in range(-96, 96)] for y in range(-144, 48)]


def resources(rom):
    """PokeMMO's own drawings."""
    return next((f for d in (Path(rom).parent.parent, *folders()) for f in [d / "data/resources.zip"] if f.exists()), None)


def costumes(rom=None):
    rom = rom or find()
    own = resources(rom)
    if not own:
        return
    files = unpack(file_at(memoryview(Path(rom).read_bytes()), SPRITES))
    OUT.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(own) as z:
        for name in z.namelist():
            m = re.fullmatch(r"costumes/\d+-(\d+)\.costume", name)
            if m and int(m[1]) in COSTUMED:
                try:
                    both = [png(trim(dressed(files, int(m[1]), z.read(name), shiny))) for shiny in (0, 1)]
                except Exception as e:          # the game changed how it keeps this one. The normal picture is shown instead
                    print("no costume picture:", name, repr(e), file=sys.stderr)
                    continue
                for data, end in zip(both, ("", "-shiny")):
                    (OUT / ("%s-costume%s.png" % (m[1], end))).write_bytes(data)


def items(rom=None):
    rom = Path(rom or find())
    files = unpack(file_at(memoryview(rom.read_bytes()), ICONS))
    OUT.mkdir(parents=True, exist_ok=True)
    own = resources(rom)
    if own:
        with zipfile.ZipFile(own) as z:
            for name, n in OWN_ITEMS.items():
                if "sprites/itemicons/%d.png" % n in z.namelist():
                    icon_file(name).write_bytes(z.read("sprites/itemicons/%d.png" % n))
    for name, (tiles, palette) in ITEMS.items():
        icon_file(name).write_bytes(png(icon(files[tiles], files[palette])))


def chosen(home):
    """The DS games the player picked in PokeMMO, which can be anywhere. Its settings hold the paths; only those lines are used."""
    try:
        text = (home / "config/main.properties").read_bytes()
    except OSError:
        return
    try:
        text = text.decode("utf-8")
    except UnicodeDecodeError:
        text = text.decode("latin-1")
    for path in re.findall(r"^client\.roms\.nds\d*[ \t]*=[ \t]*(\S.*?)[ \t\r]*$", text, re.M):
        # Java writes C:\Games as C\:\\Games, and letters like é can be \u00E9.
        path = re.sub(r"\\(?:u([0-9a-fA-F]{4})|(.))", lambda m: chr(int(m[1], 16)) if m[1] else m[2], path)
        yield home / path.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def find():
    for f in (f for d in folders() for f in (*sorted((d / "roms").glob("*.nds")), *chosen(d))):
        try:
            with open(f, "rb") as fh:
                if fh.read(16)[12:15] in (b"IRB", b"IRA"):       # Black, White
                    return f
        except (OSError, ValueError):       # moved, on a drive that isn't there, or not a path at all
            pass
    return None


def make(rom=None):
    rom = rom or find()
    if not rom:
        raise SystemExit("No Pokemon Black or White file found in PokeMMO's folder or its settings")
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
        if not all(icon_file(name).exists() for name in (*ITEMS, *OWN_ITEMS)) and find():
            items()
        if not all((OUT / ("%d-costume-shiny.png" % n)).exists() for n in COSTUMED) and find():
            costumes()
    except Exception as e:          # they're only decoration
        print("no pictures:", repr(e), file=sys.stderr)


if __name__ == "__main__":
    print("Pictures written to", make(sys.argv[1] if len(sys.argv) > 1 else None))
    items(sys.argv[1] if len(sys.argv) > 1 else None)
    costumes(sys.argv[1] if len(sys.argv) > 1 else None)
