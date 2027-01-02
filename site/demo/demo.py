"""Runs the real app inside a web page (Pyodide): same planner, no server. Loaded by worker.js."""
import json
import os

from app import export, overview, server
from app.planner import Planner
from app.store import Store


DUMP = "/home/pyodide/dump.zip"


def start(db, found, mine=False):
    """`mine`: the player's own list, which starts empty and can read the game's export."""
    server.App.store = Store(db, server.REF)
    overview._cache.update({k: rows for k, rows in found})
    overview.overview = look
    if mine:
        state = server.App.state
        server.App.state = lambda self: dict(state(self), imports="file")
    return object.__new__(server.App)


def look(mons, prices, minimum, most, seconds=9, role=None, costume=False):
    """A browser can't start helper processes, so this makes one try instead of four."""
    key = overview.signature(mons, prices, minimum, most, role, costume)
    if key not in overview._cache:
        rows = Planner(server.REF, mons, prices, None).sweep(minimum, most, seconds, 7, costume=costume, **overview.ROLES[role])
        overview._cache[key] = sorted(json.loads(json.dumps(rows)), key=lambda r: (-(r["count"] > r["have"]), -r["count"], r["steps"], r["line"]))
    return overview._cache[key]


def answer(app, path, body):
    """-> JSON text of [status, reply], like the server's own replies."""
    try:
        if path == "state":
            return json.dumps([200, app.state()])
        if path == "read-export":
            try:
                return json.dumps([200, export.read(DUMP, server.REF)])
            finally:
                os.remove(DUMP)
        return json.dumps([200, getattr(app, "api_" + path.replace("-", "_"))(json.loads(body or "{}"))])
    except (ValueError, KeyError, TypeError) as e:
        return json.dumps([400, {"error": str(e) or "Something in that request was missing."}])
    except Exception as e:
        return json.dumps([500, {"error": "Something went wrong: %s" % e}])
