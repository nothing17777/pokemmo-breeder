"""Read a screen recording of a PC box: one draft per slot that was selected.

The Swift reader looks at every frame and reports each change of the panel, so
it doesn't matter how fast or evenly the player moves. Readings are grouped by
box name and slot. That keeps identical twins apart and shows which filled
slots were never read.
"""
import collections
import difflib
import json
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path

from . import places, screenshot
from .reference import LOOKALIKE

JOBS = {}
LAG = 0.15       # seconds; the outline moves this much ahead of the panel at most
STEADY = 9       # frames; looks shorter than this may catch the panel mid-change
SIGN = 24        # corner colour score; real signs measure 30 or more, none 0-1


def box_names(shots):
    """Text drawn over the title, or a passing misread, gives odd names; settle on the usual ones."""
    looks, layouts = collections.Counter(), collections.defaultdict(set)
    for s in shots:
        t = s["title"].strip()
        if t:
            looks[t] += s["n"]
            layouts[t].add(s["occ"])
    out = {}
    for t, n in looks.items():
        out[t] = t
        ends = [k for k in looks if t.endswith(" " + k)]
        inside = [k for k in looks if k != t and " %s " % k in t and looks[k] > n]       # hover text on both sides
        if (ends or inside) and re.search(r":|\d\s*/\s*\d|\d\d \d\d", t):
            out[t] = min(ends, key=len) if ends else max(inside, key=looks.get)
        elif n < 100 and any(around(t, k) and looks[k] > 3 * n and layouts[k] & layouts[t] for k in looks):
            out[t] = max((k for k in looks if around(t, k) and looks[k] > 3 * n and layouts[k] & layouts[t]), key=looks.get)
        elif n < 30:         # half a second: a real box with the very same layout would be a big coincidence
            alike = [(difflib.SequenceMatcher(None, t, k).ratio(), k) for k in looks if looks[k] > 3 * n and layouts[k] & layouts[t]]
            if alike and max(alike)[0] >= 0.6:
                out[t] = max(alike)[1]
    return out


def around(text, name):
    """Is this the box name with something else read before or after it?"""
    return text != name and (text.startswith(name + " ") or text.endswith(" " + name))


def merge(shots, ref):
    """-> (Pokemon found, [{box, slot}] that hold something but were never read)"""
    shots = [dict(s, title=s["title"].translate(LOOKALIKE)) for s in shots]
    names = box_names(shots)
    slots, filled, loose, before = {}, collections.defaultdict(collections.Counter), {}, (None, None)
    blank = set()        # selected, but the panel stayed empty: a cursor on the slot can look like a level
    for s in sorted(shots, key=lambda s: s["i"]):
        box = names.get(s["title"].strip(), "")
        if box and len(s["occ"]) == 60:
            filled[box][s["occ"]] += s["n"]
        if not s["boxes"]:
            if s["n"] >= 6:
                blank.add((box, s["cell"]))
            continue
        # Nothing in the panel starts this far right; it's the edge of a hover box over the grid.
        d = screenshot.parse([b for b in s["boxes"] if b["x"] < 0.8], ref)
        p = d["draft"]
        if not p["species"] or None in p["ivs"]:
            continue
        p["alpha"], p["shiny"] = s["red"] >= SIGN, s["gold"] >= SIGN
        ident = (p["species"], tuple(p["ivs"]), p["nature"])
        spot = (box, s["cell"]) if box and s["cell"] >= 0 else None
        # The outline moves just before the panel does. A short look that repeats the last
        # slot's Pokemon is that delay, not a twin. Otherwise the longest look wins.
        stale = before[1] == ident and before[0] != spot and s["t1"] - s["t0"] < LAG
        if stale or spot and s["occ"][s["cell"]] == "0":
            continue
        before = (spot, ident)
        rank = (s["n"], -len(d["unsure"]), len(p["moves"]))
        table, k = (slots, spot) if spot else (loose, ident)
        # Two boxes can share a name. A clearly different Pokemon in the same slot belongs to
        # another box of that name if the layout differs too, or if both got a proper look.
        while spot and k in table and different(table[k][3], ident) and (
                unlike(table[k][1]["occ"], s["occ"]) or min(table[k][0][0], s["n"]) >= STEADY):
            k = (k[0], k[1], k[2] + 1 if len(k) > 2 else 2)
        if k not in table or rank > table[k][0]:
            table[k] = (rank, s, d, ident)
    found = []
    seen = {v[3] for v in slots.values()}
    rows = list(slots.items()) + [((None, -1), v) for i, v in loose.items() if i not in seen]
    for (box, cell, *copy), (rank, s, d, _) in sorted(rows, key=lambda r: r[1][1]["i"]):
        found.append({"draft": d["draft"], "unsure": d["unsure"], "frames": rank[0], "frame": s["i"],
                      "box": "%s (%d)" % (box, copy[0]) if copy else box, "slot": where(cell)})
    missed = []
    for box, seen_as in filled.items():
        # Usually one layout. Same-named boxes give several, and a slot filled in two needs two Pokemon.
        layouts = []
        for occ, n in seen_as.most_common():
            if n >= STEADY and all(unlike(occ, o) for o in layouts):
                layouts.append(occ)
        read = collections.Counter(k[1] for k in slots if k[0] == box)
        if read:
            for i in range(60):
                short = sum(o[i] == "1" for o in layouts) - read[i]
                if read[i] or (box, i) not in blank:
                    missed += [{"box": box, "slot": where(i)}] * max(0, short)
    return found, missed


def unlike(a, b):
    return sum(x != y for x, y in zip(a, b)) > 3


def different(a, b):
    return a[0] != b[0] or sum(x != y for x, y in zip(a[1], b[1])) > 2


def where(cell):
    return "row %d, column %d" % (cell // 10 + 1, cell % 10 + 1) if cell >= 0 else ""


def look(shot, ref):
    """What was just read, to show while the rest is being read. None if no Pokemon was open."""
    d = screenshot.parse([b for b in shot["boxes"] if b["x"] < 0.8], ref)
    p = d["draft"]
    if not p["species"] or None in p["ivs"]:
        return None
    p["alpha"], p["shiny"] = shot["red"] >= SIGN, shot["gold"] >= SIGN
    # Text places are parts of the panel's lower 12.25 of 19.4 rows; the saved picture shows all of it.
    skip = [b["y"] for b in shot["boxes"] if b["text"].startswith("Marking")]        # symbols, not read
    marks = [[round(v, 4) for v in (b["x"], (7.15 + 12.25 * b["y"]) / 19.4, b["w"], b["h"] * 12.25 / 19.4)] for b in shot["boxes"] if 0.17 < b["x"] < 0.8 and all(abs(b["y"] - y) > 0.03 for y in skip)]
    return {"frame": shot["i"], "at": shot["t0"], "draft": p, "unsure": d["unsure"], "marks": marks, "box": shot["title"].strip().translate(LOOKALIKE)}


class Job:
    def __init__(self, video, ref):
        self.id = uuid.uuid4().hex
        self.dir = Path(tempfile.mkdtemp(prefix="breeder-"))
        self.video, self.ref = video, ref
        self.at, self.of, self.error, self.result, self.missed = 0, 0, None, None, []
        self.seen, self.now, self.last = set(), None, []       # what's been read so far
        for old in list(JOBS.values()):      # only the latest recording is kept around
            if old.result is not None or old.error:
                shutil.rmtree(old.dir, ignore_errors=True)
                JOBS.pop(old.id, None)
        JOBS[self.id] = self
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            shots = []
            with tempfile.TemporaryFile("w+") as err:
                p = subprocess.Popen([str(screenshot.tool()), "--video", str(self.video), str(self.dir)],
                                     stdout=subprocess.PIPE, stderr=err, text=True, **places.HIDDEN)
                for line in p.stdout:
                    d = json.loads(line)
                    if d["type"] == "progress":
                        self.at, self.of = d["at"], d["of"]
                    elif d["type"] == "shot":
                        shots.append(d)
                        self.show(d)
                if p.wait():
                    err.seek(0)
                    raise screenshot.ReadError(err.read().strip()[-300:] or "The recording couldn't be read.")
            found, self.missed = merge(shots, self.ref)
            keep = {e["frame"] for e in found}
            for f in self.dir.glob("*.png"):
                if int(f.stem) not in keep:
                    f.unlink()
            self.result = found
        except Exception as e:
            self.error = str(e)
        finally:
            Path(self.video).unlink(missing_ok=True)

    def show(self, shot):
        now = look(shot, self.ref) if shot["boxes"] else None
        if not now:
            return
        p = now["draft"]
        ident = (p["species"], tuple(p["ivs"]), p["nature"])
        if ident not in self.seen:
            self.seen.add(ident)
            self.last = (self.last + [{"id": len(self.seen), "species": p["species"], "shiny": p["shiny"], "alpha": p["alpha"]}])[-40:]
        if not self.now or now["at"] >= self.now["at"]:       # several are read at once, so they can finish out of order
            self.now = now

    def status(self):
        return {"id": self.id, "at": self.at, "of": self.of, "error": self.error, "result": self.result, "missed": self.missed,
                "seen": len(self.seen), "now": None if self.result is not None else self.now, "last": self.last if self.result is None else []}
