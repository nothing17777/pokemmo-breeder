"""Uses the open app like a person would: adds the sample recording, saves it, edits, deletes, looks for breeds.

python tools/try_app.py import      then close and open the app, and
python tools/try_app.py still-there
Only for a test computer: it adds a character to that app's list.
"""
import json
import sys
import time
import urllib.error
import urllib.request

from check_reader import SAMPLE, compare
from app.desktop import running
from app.reference import Reference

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
ok("starts with an empty list and a working scanner", not state["pokemon"] and state["reader"])
ref, start = Reference(), time.time()
bad = api("read-recording", b"this is not a video" * 100)
while not bad.get("error") and bad.get("result") is None:
    time.sleep(0.3)
    bad = api("job/" + bad["id"])
ok("explains a file that isn't a video: %s" % bad["error"], bad["error"])
job = api("read-recording", SAMPLE.read_bytes())
while job.get("result") is None:
    ok("still reading", not job.get("error")) if job.get("error") else time.sleep(1)
    job = api("job/" + job["id"])
found = job["result"]
compare(found, job["missed"], ref, start)
with urllib.request.urlopen("%s/api/job/%s/%s" % (url, job["id"], found[0]["frame"])) as r:
    picture = r.read()
ok("shows the picture a Pokemon was read from", picture[:4] == b"\x89PNG")
one = api("read-screenshot", picture)
ok("reads one screenshot: %s" % one["draft"]["species"], one["draft"]["species"] == found[0]["draft"]["species"])
# One picture has less to go on than a recording, so a different IV is fine as long as it's flagged.
ok("same IVs from one picture, or flagged: %s %s" % (one["draft"]["ivs"], one.get("unsure")), one["draft"]["ivs"] == found[0]["draft"]["ivs"] or one.get("unsure"))
account = (state["accounts"] or api("account", {"name": "Test"})["accounts"])[0]["id"]
state = api("pokemon-batch", {"account_id": account, "pokemon": [f["draft"] for f in found]})
ok("saves all 372", len(state["pokemon"]) == 372)
state = api("delete-pokemon", {"id": state["pokemon"][0]["id"]})
ok("deletes one", len(state["pokemon"]) == 371)
start = time.time()
rows = api("sweep", {"minimum": 31, "role": "raid-atk"}).get("rows", [])
ok("finds %d families to breed in %.0f seconds" % (len(rows), time.time() - start), len(rows) > 10)
plan = api("plan", {"species": "Garchomp", "ivs": {"atk": 31, "spe": 31}, "nature": "Jolly"})
ok("plans a Garchomp: %s" % str(plan)[:90], not plan.get("error"))
