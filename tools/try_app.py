"""Uses the open app like a person would: adds a game export, saves it, deletes one, looks for breeds.

python tools/try_app.py import      then close and open the app, and
python tools/try_app.py still-there
Only for a test computer: it adds a character to that app's list.
"""
import io
import json
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.desktop import running
from app.reference import Reference
from app.store import Store

FIELDS = ("species", "level", "gender", "nature", "ability", "ivs", "evs", "moves", "hidden", "alpha", "shiny")

for _ in range(120):
    url = running()
    if url:
        break
    time.sleep(0.5)
else:
    sys.exit("The app isn't open.")


def api(path, body=None):
    data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url + "/api/" + path, data), timeout=300) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": json.load(e)["error"]}


def ok(name, right):
    print("ok     " if right else "WRONG  ", name)
    if not right:
        sys.exit(1)


state = api("state")
if sys.argv[1] == "still-there":
    ok("the list is still there after closing the app (%d)" % len(state["pokemon"]), len(state["pokemon"]) == 371)
    sys.exit()
ok("starts with an empty list", not state["pokemon"])
bad = api("read-export", b"this is not an export" * 100)
ok("explains a file that isn't an export: %s" % bad.get("error"), bad.get("error"))
with tempfile.TemporaryDirectory() as d:       # a copy: opening an older list upgrades the file
    truth = Store(shutil.copy(Path(__file__).resolve().parent.parent / "tests/sample-list.sqlite", d), Reference()).pokemon()
row = lambda i, p: {"object_id": str(i), "species_name": p["species"], "gender": {"M": 0, "F": 1}.get(p["gender"], -1), "level": p["level"], "nature_name": p["nature"],
                    "ability_name": p["ability"], "hidden_ability": bool(p["hidden"]), "ivs": "/".join(map(str, p["ivs"])), "evs": "/".join(map(str, p["evs"] or [0] * 6)), "ot": "Test",
                    "alpha": bool(p["alpha"]), "shiny": bool(p["shiny"]), "secret_shiny": False, "moves": [{"move_name": m} for m in p["moves"]]}
dump = io.BytesIO()
with zipfile.ZipFile(dump, "w") as z:
    z.writestr("data/monsters.json", json.dumps({"pc": [row(i, p) for i, p in enumerate(truth)]}))
start, read = time.time(), api("read-export", dump.getvalue())
same = lambda p: [(p[f] or [0] * 6) if f == "evs" else bool(p[f]) if f in ("hidden", "alpha", "shiny") else p[f] for f in FIELDS]
wrong = [(p["species"], f["species"]) for p, f in zip(truth, read.get("found", [])) if same(p) != same(f)]
ok("reads all %d exactly in %.1f seconds %s" % (len(truth), time.time() - start, wrong[:5] or read.get("error") or read["skipped"]), len(read.get("found", [])) == len(truth) == 372 and not wrong and not read["skipped"])
account = (state["accounts"] or api("account", {"name": "Test"})["accounts"])[0]["id"]
state = api("import-export", {"account_id": account, "ot": "Test", "pokemon": read["found"]})
ok("saves all 372", len(state["pokemon"]) == 372)
state = api("delete-pokemon", {"id": state["pokemon"][0]["id"]})
ok("deletes one", len(state["pokemon"]) == 371)
start = time.time()
rows = api("sweep", {"minimum": 31, "role": "raid-atk"}).get("rows", [])
ok("finds %d families to breed in %.0f seconds" % (len(rows), time.time() - start), len(rows) > 10)
plan = api("plan", {"species": "Garchomp", "ivs": {"atk": 31, "spe": 31}, "nature": "Jolly"})
ok("plans a Garchomp: %s" % str(plan)[:90], not plan.get("error"))
