"""Local web server: python3 -m app.server"""
import argparse
import json
import re
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import export, game, hunt, overview, pictures, raids, recording, screenshot, shiny, sync, update
from .planner import DEFAULTS, Planner, PlanError, pair_odds
from .places import DB, PICTURES, ROOT, VERSION
from .reference import NATURES, POWER, STAT_NAMES, STATS, Reference, gift, raid, raider_natures, support, trained
from .store import Store

REF = Reference()
GUIDES = raids.load()
WEB = ROOT / "web"
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml", ".png": "image/png", ".gif": "image/gif", ".json": "application/json"}
LIMIT = 25 * 1024 * 1024
VIDEO_LIMIT = 4 * 1024 ** 3


RAID = {"raid-atk": raider_natures("atk"), "raid-spa": raider_natures("spa")}


def reference():
    species = []
    for s in REF.species.values():
        line = REF.line(s["name"])
        ok = bool(REF.breedable(line)) and s["name"] != "Ditto"
        species.append({"id": s["id"], "name": s["name"], "line": line, "male": s["male"], "groups": s["groups"], "abilities": s["abilities"],
                        "hidden": s["hidden"], "breeds": s["breeds"], "target": ok, "types": s["types"], "from": s["from"], "baby": s["baby"], "costume": s.get("costume"),
                        "egg": sorted(REF.egg_moves(line)) if ok else [],
                        "natural": sorted(REF.natural(line, upto=s["name"])) if ok else []})
    return {"species": species, "moves": REF.moves, "move_types": REF.move_types, "natures": NATURES, "raid": RAID, "power": POWER, "stats": STATS, "stat_names": STAT_NAMES}


class App(BaseHTTPRequestHandler):
    fits = (None, {})        # the list as it was, and who fits what in the raids
    store = drawing = sync = None        # sync: keeps the list up to date from the exports; not on the website
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, body, status=200, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=86400" if kind == "image/png" and "/pokemon/" in self.path else "no-store")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        """Refuse other websites trying to reach this server through your browser."""
        host = re.sub(r":\d+$", "", self.headers.get("Host", ""))
        origin = self.headers.get("Origin")
        return host in ("127.0.0.1", "localhost") and (
            origin is None or re.sub(r"^https?://", "", origin) == self.headers.get("Host"))

    def do_GET(self):
        if not self.local():
            return self.send({"error": "Local use only."}, 403)
        path = self.path.split("?")[0]
        if path == "/api/hello":
            return self.send({"app": "pokemmo-breeder"})
        if path == "/api/reference":
            return self.send(reference())
        if path == "/api/export-ready":
            if self.sync:
                self.sync.hold()        # the import window is open, so the player is choosing the account there
            there, homes = export.ready(), game.folders()
            return self.send({"at": there and there[1], "game": bool(homes), "file": str(there[0] if there else homes[0] / export.WHERE[0]) if homes else None})
        if path == "/api/sync":
            return self.send(self.sync.status() if self.sync else {"version": 0, "pending": None, "error": None})
        if path == "/api/update":
            return self.send(dict(update.now))
        if path == "/api/state":
            return self.send(self.state())
        m = re.fullmatch(r"/api/job/([0-9a-f]{32})(?:/(\d{1,6}))?", path)
        if m:
            job = recording.JOBS.get(m.group(1))
            if not job:
                return self.send({"error": "That recording is no longer loaded."}, 404)
            if not m.group(2):
                return self.send(job.status())
            shot = job.dir / ("%05d.png" % int(m.group(2)))
            return self.send(shot.read_bytes(), kind="image/png") if shot.is_file() else self.send({"error": "Not found."}, 404)
        root, name = (PICTURES, path[9:]) if path.startswith("/pokemon/") else (WEB, path.lstrip("/") or "index.html")
        if path == "/pokemon/colours.json" and self.drawing:
            self.drawing.join(20)           # first start: wait for the pictures
        f = (root / name).resolve()
        if root.resolve() not in f.parents or not f.is_file():
            return self.send({"error": "Not found."}, 404)
        self.send(f.read_bytes(), kind=TYPES.get(f.suffix, "application/octet-stream"))

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if self.path == "/api/read-export" and self.local() and 0 < size <= VIDEO_LIMIT:
            with tempfile.TemporaryFile() as fh:
                while size:
                    chunk = self.rfile.read(min(size, 1 << 20))
                    if not chunk:
                        break
                    fh.write(chunk)
                    size -= len(chunk)
                try:
                    return self.send(export.read(fh, REF))
                except export.ExportError as e:
                    return self.send({"error": str(e)}, 400)
        if self.path == "/api/read-recording" and self.local() and 0 < size <= VIDEO_LIMIT:
            chunk = self.rfile.read(min(size, 1 << 20))
            kind = ".mkv" if chunk[:4] == b"\x1aE\xdf\xa3" else ".mov" if chunk[4:12] == b"ftypqt  " else ".mp4"       # Windows goes by the name
            with tempfile.NamedTemporaryFile(suffix=kind, delete=False) as fh:
                while chunk:
                    fh.write(chunk)
                    size -= len(chunk)
                    chunk = self.rfile.read(min(size, 1 << 20)) if size else b""
            return self.send(recording.Job(fh.name, REF).status())
        if not self.local() or size > LIMIT:
            self.close_connection = True
            return self.send({"error": "Images can be up to 25 MB." if size > LIMIT else "Local use only."}, 403)
        raw = self.rfile.read(size)
        try:
            if self.path == "/api/read-screenshot":
                return self.send(screenshot.parse(screenshot.read_text(raw), REF))
            body = json.loads(raw or b"{}")
            route = getattr(self, "api_" + self.path.replace("/api/", "", 1).replace("-", "_"), None)
            if not route or not self.path.startswith("/api/"):
                return self.send({"error": "Not found."}, 404)
            self.send(route(body))
        except (ValueError, KeyError, TypeError, screenshot.ReadError) as e:
            self.send({"error": str(e) or "Something in that request was missing."}, 400)
        except Exception as e:
            print("error in", self.path, repr(e), file=sys.stderr)
            self.send({"error": "Something went wrong: %s" % e}, 500)

    def state(self):
        return {"version": VERSION, "can_update": update.can(), "auto": bool(self.sync), "updates": self.store.updates(), "missing": self.store.missing(),
                "accounts": self.store.accounts(), "pokemon": [dict(p, raid=self.role(p), support=support(p), hits=REF.hits(p), trained=trained(p), gift=gift(p)) for p in self.store.pokemon()],
                "prices": dict(DEFAULTS, **self.store.settings()), "reader": screenshot.READER, "imports": sys.platform != "emscripten"}

    def chosen(self, b):
        chosen, spare = b.get("accounts"), set(b.get("spare") or ())
        mons, spared = [], []
        for p in self.store.pokemon():
            if chosen and p["account_id"] not in chosen:
                continue
            if p["id"] in spare:            # it has a place in a raid team
                continue
            if b.get("shiny") and not p["shiny"]:       # and only a shiny breeds with a shiny
                continue
            if b.get("alpha") and not p["alpha"]:       # an egg is only an Alpha if both parents are
                continue
            why = ("starter or gift" if gift(p) else "raid Pokémon" if (self.role(p) or p["raider"] == "support" and not p["stock"]) and not b.get("use_raid") else "EV trained" if trained(p) and not p["stock"] and not b.get("use_raid") else "Alpha" if p["alpha"] and not (b.get("use_alpha") or b.get("alpha")) else
                   "marked keep" if p["keep"] else "shiny" if p["shiny"] and not b.get("shiny") else "with a costume" if p.get("costume") and not b.get("costume") else None)
            if why:
                spared.append((p, why))
            if why not in ("raid Pokémon", "EV trained", "Alpha"):      # the planner leaves the others out itself
                mons.append(dict(p, shiny=False) if b.get("shiny") else p)       # all shinies, so the planner can treat them alike
        return mons, dict(DEFAULTS, **self.store.settings()), spared

    def unlock(self, b, mins, extra, missing):
        """Say so when something missing is owned, but protected from breeding."""
        for allow, words in (({"use_raid": True}, "raid and trained Pokémon"), ({"use_alpha": True}, "Alphas"), ({"use_raid": True, "use_alpha": True}, "raid and trained Pokémon and Alphas")):
            if all(b.get(k) for k in allow) or b.get("alpha") and "use_alpha" in allow:
                continue
            mons, prices, _ = self.chosen(dict(b, **allow))
            try:
                n = len(Planner(REF, mons, prices, b.get("home")).plan(b.get("species"), mins, *extra, costume=bool(b.get("costume")))["buys"])
            except PlanError:
                continue
            if n < missing:
                return ["You own some of what's missing, but it's protected. If you allow using up your %s, you'd need to get %s." % (words, n or "nothing")]
        line = REF.line(b["species"])
        if REF.costume(line) and not b.get("costume") and any(p["costume"] and REF.line(p["species"]) == line for p in self.store.pokemon()):
            mons, prices, _ = self.chosen(dict(b, costume=True))
            try:
                if len(Planner(REF, mons, prices, b.get("home")).plan(b["species"], mins, *extra, partial=False, costume=True)["buys"]) < missing:
                    return ["One of yours with a costume could help here. Press the costume button above to plan with it, and the baby keeps the costume."]
            except PlanError:
                pass
        return []

    @staticmethod
    def role(p):
        return None if p["stock"] else raid(p)

    @staticmethod
    def already(spared, b, mins):
        """A Pokemon that's kept out of breeding but already is what's being asked for."""
        if b.get("species") not in REF.species:
            return None
        line = REF.line(b["species"])
        for p, why in spared:
            if (p["species"] != "Ditto" and REF.line(p["species"]) == line and all((p["ivs"][i] or 0) >= mins.get(s, 0) for i, s in enumerate(STATS))
                    and (not b.get("nature") or p["nature"] in b["nature"] if isinstance(b.get("nature"), list) else b.get("nature") in (None, "", p["nature"])) and b.get("ability") in (None, "", p["ability"])
                    and (p.get("costume") or not b.get("costume")) and b.get("gender") in (None, "", p["gender"]) and set(b.get("moves") or []) <= set(p["moves"])):
                return {"id": p["id"], "why": why}
        return None

    def api_account(self, b):
        id = self.store.save_account(b.get("name"), b.get("id"))
        if "shares" in b:
            self.store.share_box(id, b["shares"])
        if "ot" in b:
            self.store.set_ot(id, b["ot"])
        return self.state()

    def api_delete_account(self, b):
        self.store.delete_account(b["id"])
        return self.state()

    def api_pokemon(self, b):
        self.store.save_pokemon(b["pokemon"], b.get("id"), b.get("consumes") or ())
        return self.state()

    def api_pokemon_batch(self, b):
        self.store.save_many(b["account_id"], b["pokemon"])
        return self.state()

    def api_import_export(self, b):
        self.store.save_export(b["account_id"], b["pokemon"], b.get("ot"), b.get("gone") or ())
        return self.state()

    def api_delete_pokemon(self, b):
        self.store.delete_pokemon(b["id"])
        return self.state()

    def api_settings(self, b):
        self.store.save_settings(b)
        return self.state()

    def api_plan(self, b):
        mins = {s: int(v) for s, v in (b.get("ivs") or {}).items() if s in STATS and v}
        if any(not 1 <= v <= 31 for v in mins.values()):
            raise PlanError("IVs go from 1 to 31.")
        role = b.get("nature") if b.get("nature") in overview.ROLES else None
        b = dict(b, nature=RAID.get(b.get("nature"), b.get("nature")) or None)
        if b["nature"] and not isinstance(b["nature"], list) and b["nature"] not in NATURES:
            raise PlanError("Unknown nature.")
        if len(b.get("moves") or []) > 4:
            raise PlanError("A Pokémon knows at most four moves.")
        mons, prices, spared = self.chosen(b)
        extra = [b.get("nature") or None, b.get("moves") or [], b.get("ability") or None, b.get("gender") or None]
        out = Planner(REF, mons, prices, b.get("home")).plan(b.get("species"), mins, *extra, costume=bool(b.get("costume")))
        if not any(extra[1:]) and (role or not extra[0]):
            species = REF.species[b["species"]]        # a grown form is bred as its line, unless its gender is set
            line = REF.by_id[REF.line(species["name"])]
            known = None if species["male"] != line["male"] else overview.promised(mons, prices, line["name"], mins, role, bool(b.get("costume")))
            if known and (out["buys"] or known["cost"] < out["cost"]):
                out = dict(out, partial=None, gap=None, **known)
        if out["buys"]:
            far = ["This is a long way off with what you own. Asking for fewer 31s cuts the list a lot, because each extra one roughly doubles it."] if len(out["buys"]) > 12 else []
            if b.get("shiny"):
                far.append("This counts only on what's certain. Shiny pairs also pass the better IV in two more stats, so check each pair's real odds before you buy more.")
            out = dict(out, notes=far + self.unlock(b, mins, extra, len(out["buys"])) + out["notes"])
        login = {a["id"]: a["login"] for a in self.store.accounts()}
        for part in (out, out["partial"] or {}):
            for t in part.get("trades", ()):
                t["box"] = login.get(t["from"]) == login.get(t["to"])
        skipped = dict(out["skipped"])
        for why in ("raid Pokémon", "EV trained", "Alpha"):
            n = sum(w == why for _, w in spared)
            if n:
                skipped[why] = n
        return dict(out, skipped=skipped, already=self.already(spared, b, mins))

    def api_raid_cost(self, b):
        """Roughly what it costs to breed one Pokemon for a raid team: `cost` is items and gender fees, `bought` the parents still missing."""
        mins = {s: int(v) for s, v in (b.get("ivs") or {}).items() if s in STATS and v}
        mons, prices, _ = self.chosen(b)
        try:
            out = Planner(REF, mons, prices, b.get("home")).plan(b.get("species"), mins, b.get("nature") or None, b.get("moves") or [], b.get("ability") or None, budget=1.0, partial=False)
        except PlanError as e:
            return {"error_text": str(e)}
        return {"cost": out["cost"], "breeds": out["breeds"], "buys": len(out["buys"]), "hidden": sum(x["hidden"] for x in out["buys"]), "bought": len(out["buys"]) * prices["parent"],
                "uses": out["uses"], "nature": out["nature"] if out["nature"] in NATURES else None}

    def api_shiny(self, b):
        mons = [p for p in self.store.pokemon() if p["shiny"] and (not b.get("accounts") or p["account_id"] in b["accounts"])]
        return shiny.pairs(REF, mons, dict(DEFAULTS, **self.store.settings()), {a["id"]: a["ot"] for a in self.store.accounts()},
                           b.get("want") or STATS, shiny.wanted(b.get("nature"), RAID))

    def api_hunt(self, b):
        if b.get("species") not in REF.species:
            raise ValueError("Choose which Pokémon you want as a shiny.")
        mons = [dict(p, raid=bool(self.role(p) or p["raider"] == "support" and not p["stock"])) for p in self.store.pokemon()
                if not b.get("accounts") or p["account_id"] in b["accounts"]]
        return hunt.hunt(REF, b["species"], mons, {a["id"]: a["ot"] for a in self.store.accounts()})

    def api_raids(self, b):
        mons, only = self.store.pokemon(), b.get("only")          # only: one guide, after a choice in it changed
        now = json.dumps(mons)
        if App.fits[0] != now:
            App.fits = (now, {})
        kept, people, picks, who, out = App.fits[1], self.store.accounts(), b.get("picks") or {}, b.get("character"), []
        for g in GUIDES:
            name = "%s|%s" % (g["name"], g["strategy"])
            if only and name != only:
                continue
            mine = {k: v for k, v in picks.items() if k.startswith(name + "|")}
            what = json.dumps(["teams", name, mine, who, people], sort_keys=True)
            if what not in kept:
                kept[what] = raids.board(REF, [g], mons, people, mine, who, kept)[0]
            out.append(kept[what])
        return {"raids": out, "boosters": {i: t for t, names in raids.PLATES.items() for i in names}}

    def api_show_export(self, b):
        return {"found": export.show()}

    def api_use_export(self, b):
        there = export.ready()
        if not there:
            raise ValueError("The game hasn't made an export on this computer yet.")
        if self.sync:
            self.sync.handled(there[1])
        return export.read(there[0], REF)

    def api_sync_answer(self, b):
        self.sync.answer(b["key"], b.get("account_id"), b.get("name"))
        return self.state()

    def api_sync_undo(self, b):
        self.store.undo_update(b["id"])
        return self.state()

    def api_update(self, b):
        return update.start()

    def api_missing(self, b):
        self.store.settle_missing(b["ids"], bool(b.get("still")))
        return self.state()

    def api_sweep(self, b):
        mons, prices, spared = self.chosen(b)
        role, costume = b.get("role") or None, bool(b.get("costume"))
        if role not in overview.ROLES:
            raise ValueError("Unknown role.")
        side = role and overview.ROLES[role]["must"][0]
        least = 30 if role in RAID else min(31, max(1, int(b.get("minimum") or 31)))
        try:
            rows = overview.overview(mons, prices, least, min(99, max(1, int(b.get("most") or 99))), role=role, costume=costume)
        except overview.Replaced:
            return {"rows": [], "replaced": True}
        have = {}            # what's kept out of breeding still counts as owned
        for p, _ in spared:
            if costume and not p.get("costume"):
                continue
            line = REF.by_id[REF.line(p["species"])]["name"]
            have[line] = max(have.get(line, 0), sum((v or 0) >= least for s, v in zip(STATS, p["ivs"]) if not role or s in overview.ROLES[role]["want"]))
        rows = [dict({k: v for k, v in r.items() if k != "plan"}, cost=r["plan"]["cost"] if r["plan"] else 0, nature=r["plan"]["nature"] if r["plan"] else None, have=max(r["have"], have.get(r["line"], 0))) for r in rows]
        if role:
            done, fast = {}, {}        # raiders owned with an attack nature, and with a Speed one
            for p in self.store.pokemon():
                if role in RAID and (p["alpha"] or not b.get("alpha")) and (p["costume"] or not costume) and (p["shiny"] or not b.get("shiny")) and (not b.get("accounts") or p["account_id"] in b["accounts"]) and raid(p) == {"atk": "physical", "spa": "special"}[side]:
                    ln = REF.line(p["species"])
                    pile = done if p["nature"] in RAID[role] or p["raider"] else fast
                    pile[ln] = pile.get(ln, 0) + 1
            kept = []
            for r in rows:
                ln = REF.line(r["line"])
                names = REF.attackers(ln, side)
                if names:
                    ready = done.get(ln, 0)
                    kept.append(dict(r, final=names[0], also=names[1:], ready=ready, fast=fast.get(ln, 0), **({"have": 2 if ready else 0} if role in RAID else {})))
            rows = kept
        for r in rows:
            top = REF.species[r["final"]]
            r["power"] = REF.power(top, side) if side else max(REF.power(top, "atk"), REF.power(top, "spa"))
        rows.sort(key=lambda r: (-r["count"], r["cost"], r["steps"], -r["power"], r["line"]))
        return {"rows": rows}

    def api_pair(self, b):
        mons = {p["id"]: p for p in self.store.pokemon()}
        if b.get("a") not in mons or b.get("b") not in mons:
            raise ValueError("Pick two Pokémon.")
        return pair_odds(REF, mons[b["a"]], mons[b["b"]], b.get("item_a"), b.get("item_b"),
                         {s: int(v) for s, v in (b.get("ivs") or {}).items()})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8420)
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    App.store = Store(a.db, REF)
    App.drawing = threading.Thread(target=pictures.once, daemon=True)
    App.drawing.start()
    App.sync = sync.Sync(App.store, REF).start()
    url = "http://127.0.0.1:%d" % a.port
    try:
        server = ThreadingHTTPServer(("127.0.0.1", a.port), App)
    except OSError:
        print("Port %d is busy. If the app is already open, go to %s" % (a.port, url))
        return
    print("Breeder is running at %s  (Ctrl+C to stop)" % url)
    if not a.no_browser:
        threading.Timer(0.4, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
