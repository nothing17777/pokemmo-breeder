"""Reads media/sample-recording.mp4 and compares it with the 372 Pokemon that are really in it.

python tools/check_reader.py <reader program> [output folder] [another copy of the recording]
"""
import collections
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.recording import merge
from app.reference import Reference
from app.store import Store

FIELDS = ("species", "level", "gender", "nature", "ability", "ivs", "evs", "moves", "hidden", "alpha", "shiny")
SAMPLE = ROOT / "media/sample-recording.mp4"


def compare(found, missed, ref, start):
    """Prints every difference -> how many are completely right."""
    with tempfile.TemporaryDirectory() as d:       # a copy: opening an older list upgrades the file
        store = Store(Path(shutil.copy(ROOT / "media/sample-recording.sqlite", d)), ref)
        truth = store.pokemon()
    flat = lambda p: {f: (p[f] or [0] * 6) if f == "evs" else bool(p[f]) if f in ("hidden", "alpha", "shiny") else p[f] for f in FIELDS}
    left, silent, exact, fields = [flat(p) for p in truth], 0, 0, collections.Counter()
    drafts = [(flat(f["draft"]), f) for f in found]
    for d, f in list(drafts):
        if d in left:
            left.remove(d)
            exact += 1
            drafts.remove((d, f))
    for d, f in drafts:
        near = max(left, key=lambda t: sum(t[k] == d[k] for k in FIELDS), default=None)
        bad = {k: (d[k], near[k]) for k in FIELDS if d[k] != near[k]} if near else {"extra": True}
        if near:
            left.remove(near)
        fields.update(list(bad))
        silent += not f["unsure"]
        print("flagged" if f["unsure"] else "SILENT ", d["species"], d["level"], f["box"], f["slot"], bad)
    print("%d found of %d, %d completely right (%.1f%%), %d wrong without a warning, %d reported missed, %.0f seconds" % (
        len(found), len(truth), exact, 100 * exact / len(truth), silent, len(missed), time.time() - start))
    print(dict(fields))
    if len(found) != len(truth) or exact < 0.9 * len(truth):
        sys.exit("The scanner got worse.")
    return exact


if __name__ == "__main__":
    ref, start = Reference(), time.time()
    out = Path(sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp())
    out.mkdir(exist_ok=True)
    text = subprocess.run([sys.argv[1], "--video", sys.argv[3] if len(sys.argv) > 3 else str(SAMPLE), str(out)], stdout=subprocess.PIPE, text=True, check=True).stdout
    (out / "shots.txt").write_text(text)
    compare(*merge([d for d in map(json.loads, text.splitlines()) if d["type"] == "shot"], ref), ref, start)
