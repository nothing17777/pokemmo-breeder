"""Turn a screenshot of a Pokemon's summary panel into a draft for the form.

Only ever a draft: a misread IV makes a plan that looks right and isn't, so
the screen asks you to check it before anything is saved.
"""
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .places import HIDDEN, PACKED, ROOT
from .reference import NATURES, final_stats, key

WINDOWS = os.name == "nt"
TOOL = ROOT / (("reader/ocr.exe" if PACKED else "build/reader/ocr.exe") if WINDOWS else "ocr" if PACKED else "build/ocr")
READER = "mac" if sys.platform == "darwin" else "windows" if WINDOWS and TOOL.exists() else False       # each uses the system's own text recognition


GEM = 6      # light blue pixels next to the ability, per 100 of the text height squared


class ReadError(RuntimeError):
    pass


def tool():
    """Path of the reader. On a Mac it's built the first time it's needed."""
    if not READER:
        raise ReadError("Reading recordings needs a Mac or Windows. From the code on Windows, first run: dotnet build app/windows/ocr.csproj -c Release -o build/reader")
    if PACKED or WINDOWS:
        return TOOL
    source = ROOT / "app" / "ocr.swift"
    if not TOOL.exists() or TOOL.stat().st_mtime < source.stat().st_mtime:
        TOOL.parent.mkdir(exist_ok=True)
        try:
            r = subprocess.run(["swiftc", "-O", str(source), "-o", str(TOOL)], capture_output=True, text=True, timeout=180)
        except FileNotFoundError:
            raise ReadError("Reading the game needs Apple's command line tools (run: xcode-select --install).")
        if r.returncode:
            raise ReadError("Couldn't build the reader: " + r.stderr[-300:])
    return TOOL


def read_text(image):
    exe = tool()
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "shot.img"
        f.write_bytes(image)
        r = subprocess.run([str(exe), str(f)], capture_output=True, text=True, timeout=60, **HIDDEN)
    if r.returncode:
        raise ReadError("That file isn't an image I can read.")
    return json.loads(r.stdout)


def lines(boxes):
    """Join boxes that sit on the same row, left to right."""
    rows = []
    for b in sorted(boxes, key=lambda b: b["y"] + b["h"] / 2):
        mid = b["y"] + b["h"] / 2
        for row in rows:
            if abs(row["mid"] - mid) < 0.45 * min(row["h"], b["h"]):
                row["boxes"].append(b)
                break
        else:
            rows.append({"mid": mid, "h": b["h"], "boxes": [b]})
    return [sorted(r["boxes"], key=lambda b: b["x"]) for r in rows]


def match(text, names, cutoff=0.8):
    k = key(text)
    if len(k) < 3:
        return None, 0
    table = {key(n): n for n in names}
    if k in table:
        return table[k], 1
    best = difflib.get_close_matches(k, table, 1, cutoff)
    return (table[best[0]], difflib.SequenceMatcher(None, k, best[0]).ratio()) if best else (None, 0)


def six(text):
    text = text.replace("O", "0").replace("o", "0").replace("l", "1").replace("I", "1").replace("|", "/")
    m = re.search(r"\d{1,3}(?:\s*/\s*\d{1,3}){5}(?!\s*/?\d)", text)
    return [int(x) for x in m.group().split("/")] if m else None


def parse(boxes, ref):
    draft = {"species": None, "level": None, "gender": None, "nature": None, "ability": None,
             "ivs": [None] * 6, "evs": None, "moves": [], "hidden": False}
    gem = shown = None
    unsure = set()
    rows = lines(boxes)
    # The panel's labels all start at one x; anything to its right (the box grid) is ignored.
    label = next((b for r in rows for b in r if key(b["text"]).startswith("nature")), None)
    left = label["x"] - 0.03 if label else 0
    right = label["x"] + max(12 * label["h"], 0.30) if label else 1
    # Values start a bit right of the labels; type badges ("ground") sit under the labels.
    value_x = label["x"] + 0.75 * label["w"] if label else 0
    after = False
    abilities = ref.abilities
    for row in rows:
        row = [b for b in row if left <= b["x"] <= right] if label else row
        if not row:
            continue
        text = " ".join(b["text"] for b in row)
        k = key(text)
        m = re.search(r"L[vyu][.,:]?\s*(\d{1,3})\s+(.*)", text)
        if m and not draft["species"]:
            draft["level"] = int(m.group(1)) if 1 <= int(m.group(1)) <= 100 else None
            rest = m.group(2)
            pink, blue = (sum(b.get(c, 0) for b in row) for c in ("pink", "blue"))
            draft["gender"] = ("F" if pink > 3 * blue else "M" if blue > 3 * pink else None) if pink + blue > 30 else None
            # The gender sign is usually read as a stray character after the name.
            name, sure = max((match(x, ref.species) for x in (re.sub(r"[♂♀]", "", rest), re.sub(r"\s+\S{1,2}$", "", rest))),
                             key=lambda r: r[1])
            if key(rest).startswith("nidoran") and draft["gender"]:      # the sign is part of the name
                name, sure = "Nidoran♀" if draft["gender"] == "F" else "Nidoran♂", 1
            draft["species"] = name
            if sure < 1:
                unsure.add("species")
        elif k.startswith("stats"):
            shown = six(text)
        elif re.match(r"\s*[I1l]V", text):
            v = six(text)
            if v and all(x <= 31 for x in v):
                draft["ivs"] = v
        elif re.match(r"\s*[E£]V", text):
            v = six(text)
            if v and all(x <= 252 for x in v) and sum(v) <= 510:
                draft["evs"] = v
        elif k.startswith("nature") and not after:        # "Nature Power" is a move
            draft["nature"], sure = match(re.sub(r"^\W*nature\W*", "", text, flags=re.I), NATURES)
            if sure < 1:
                unsure.add("nature")
        elif k.startswith("ability"):
            value = re.sub(r"^\W*ability\W*", "", text, flags=re.I)
            # The game's gem means the Hidden Ability is unlocked, even while a normal one is in use.
            gem = max((b.get("gold", 0) for b in row), default=0) > 25 or max((b.get("gem", 0) for b in row), default=0) >= GEM
            draft["ability"], sure = max((match(v, abilities) for v in (value, re.sub(r"\s+\S{1,2}$", "", value))), key=lambda r: r[1])
            if sure < 1:
                unsure.add("ability")
        elif k.startswith("moves") or k.startswith("marking"):
            after = True
            if k.startswith("marking"):
                continue        # its symbols can look like letters
        if after:
            for b in row:
                if b["x"] < value_x or len(draft["moves"]) == 4:
                    continue
                mv, _ = match(b["text"], ref.moves, 0.85)
                if mv and mv not in draft["moves"]:
                    draft["moves"].append(mv)
                elif not mv and len(key(b["text"])) > 3:
                    unsure.add("moves")
    s = ref.species.get(draft["species"])
    if s:
        if s["male"] is None:
            draft["gender"] = "N"
        elif s["male"] in (0, 1):
            draft["gender"] = "M" if s["male"] else "F"
        own = draft["ability"] == s["hidden"]
        draft["hidden"] = bool(draft["ability"] and gem)
        if draft["ability"] and (draft["ability"] not in s["abilities"] + [s["hidden"]] or own and not gem):
            unsure.add("ability")
        # The stats follow from everything else, so one misread number can't slip through.
        if shown and draft["level"] and draft["nature"] and None not in draft["ivs"] and shown != final_stats(
                s, draft["level"], draft["nature"], draft["ivs"], draft["evs"] or [0] * 6):
            unsure.add("ivs")
    for f in ("species", "gender", "nature", "ability"):
        if not draft[f]:
            unsure.add(f)
    if None in draft["ivs"]:
        unsure.add("ivs")
    if not draft["moves"]:
        unsure.add("moves")
    return {"draft": draft, "unsure": sorted(unsure),
            "found": bool(draft["species"] or None not in draft["ivs"])}
