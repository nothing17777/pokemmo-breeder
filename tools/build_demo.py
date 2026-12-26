"""Prepares the website demo's ready-made answers: python3 tools/build_demo.py <demo list.db>

Only use a list you're happy to publish. Rerun after changing the planner or data/reference.json.
"""
import json
import multiprocessing
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "site" / "demo"



def setup(found=None):
    from app import overview, server
    from app.store import Store
    server.App.store = Store(OUT / "demo.sqlite", server.REF)
    overview._cache.update(found or {})
    return object.__new__(server.App)


def begin(found):
    global APP
    APP = setup(found)


def plan(job):
    return job[0], APP.api_plan(job[1])


if __name__ == "__main__":
    from app import overview, server
    from app.reference import STATS
    shutil.copyfile(sys.argv[1], OUT / "demo.sqlite")
    with sqlite3.connect(OUT / "demo.sqlite") as c:       # other players' names stay out of the public demo
        have = {t: [r[1] for r in c.execute("PRAGMA table_info(%s)" % t)] for t in ("accounts", "pokemon")}
        for table, column in (("accounts", "ot"), ("pokemon", "ot"), ("pokemon", "uid")):
            if column in have[table]:
                c.execute("UPDATE %s SET %s=NULL" % (table, column))
    c.close()
    shutil.copyfile(ROOT / "web/pokemon/colours.json", OUT / "colours.json")
    app = setup()
    sweeps, jobs = {}, []
    found = {}
    for alpha in (False, True):
        for role in ("", "Jolly", "Adamant", "Timid", "Modest", "raid-atk", "raid-spa"):
            base = {"alpha": alpha, "accounts": [], "use_alpha": False, "use_raid": False}
            rows = app.api_sweep(dict(base, role=role, minimum=31))["rows"]
            found.update(overview._cache)          # it forgets old ones after a dozen
            sweeps["%s|%s" % (role, str(alpha).lower())] = {"rows": rows}
            for r in rows:
                if r["count"]:
                    least = 30 if role.startswith("raid") else 31
                    name, ivs = r["final"] if role else r["line"], {s: least for s in r["stats"]}
                    jobs.append(("|".join([name, role, str(alpha).lower()] + [str(ivs.get(s, "")) for s in STATS]),
                                 dict(base, species=name, nature=role, ivs=ivs, moves=[], ability="", gender="")))
            print(role or "Everything", alpha, len(rows), flush=True)
    print(len(jobs), "plans", flush=True)
    with multiprocessing.Pool(max(2, multiprocessing.cpu_count() // 2), begin, (found,)) as pool:
        plans = dict(pool.imap_unordered(plan, jobs))
    first = {"reference": server.reference(), "state": dict(app.state(), reader=False, imports=False), "sweeps": sweeps, "plans": plans}
    for name, data in (("first.json", first), ("found.json", list(found.items()))):
        (OUT / name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        print(name, (OUT / name).stat().st_size // 1024, "KB")
