"""The SQLite file holding accounts and Pokemon. Nothing leaves this computer."""
import json
import shutil
import sqlite3
import time
from pathlib import Path

from .reference import NATURES, STATS

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, login INTEGER, ot TEXT);
CREATE TABLE IF NOT EXISTS pokemon (
    id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    species TEXT NOT NULL, gender TEXT, nature TEXT, ability TEXT, level INTEGER,
    ivs TEXT NOT NULL, moves TEXT NOT NULL DEFAULT '[]',
    hidden INTEGER NOT NULL DEFAULT 0, shiny INTEGER NOT NULL DEFAULT 0,
    alpha INTEGER NOT NULL DEFAULT 0, keep INTEGER NOT NULL DEFAULT 0,
    stock INTEGER NOT NULL DEFAULT 0, costume INTEGER NOT NULL DEFAULT 0, evs TEXT, raider TEXT, ot TEXT, uid TEXT,
    note TEXT NOT NULL DEFAULT '', added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS updates (id INTEGER PRIMARY KEY, at REAL NOT NULL, account_id INTEGER NOT NULL, summary TEXT NOT NULL,
    before TEXT NOT NULL, added TEXT NOT NULL, undone INTEGER NOT NULL DEFAULT 0);
"""
# away: not in its character's newest export. 'bred' and 'gone' are out of the list; 'box' is what the player says is in the Account Box, so it still counts.
AWAY = "('bred','gone')"
UNDO = 20       # updates kept
FIELDS = ("account_id", "species", "gender", "nature", "ability", "level", "ivs", "moves",
          "hidden", "shiny", "alpha", "keep", "stock", "note", "evs", "raider", "ot", "uid", "costume")
EXACT = ("species", "gender", "nature", "ability", "level", "ivs", "moves", "hidden", "shiny", "alpha", "evs", "ot", "uid", "costume")      # what the game's export knows; the rest is the player's own
RAIDER = ("physical", "special", "support", "no")      # the player's own word on raids; None goes by the rule
FLAGS = ("hidden", "shiny", "alpha", "keep", "stock", "costume")      # stock: fine to breed away, even if it fits a raid role


class Store:
    def __init__(self, path, ref):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path, self.ref = str(path), ref
        self.keep_copy()
        self.run(self.upgrade)

    def keep_copy(self):
        """Before lists start updating by themselves for the first time: a copy of the old one next to it."""
        path = Path(self.path)
        copy = path.with_name(path.stem + "-before-auto-update.db")
        if not path.is_file() or copy.exists():
            return
        old = self.run(lambda c: [r["name"] for r in c.execute("PRAGMA table_info(pokemon)")])
        if old and "away" not in old:
            shutil.copyfile(path, copy)

    @staticmethod
    def upgrade(c):
        c.executescript(SCHEMA)
        for table, name, kind in (("accounts", "login", "INTEGER"), ("accounts", "ot", "TEXT"), ("pokemon", "stock", "INTEGER NOT NULL DEFAULT 0"),
                                  ("pokemon", "evs", "TEXT"), ("pokemon", "raider", "TEXT"), ("pokemon", "ot", "TEXT"), ("pokemon", "uid", "TEXT"), ("pokemon", "away", "TEXT"),
                                  ("pokemon", "costume", "INTEGER NOT NULL DEFAULT 0")):
            if name not in [r["name"] for r in c.execute("PRAGMA table_info(%s)" % table)]:
                c.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, kind))

    def connect(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        return c

    def run(self, fn):
        c = self.connect()
        try:
            with c:
                return fn(c)
        finally:
            c.close()

    def accounts(self):
        return self.run(lambda c: [dict(r) for r in c.execute("SELECT id, name, COALESCE(login, id) AS login, ot FROM accounts ORDER BY id")])

    def save_account(self, name, id=None):
        name = str(name or "").strip()[:40]
        if not name:
            raise ValueError("Give the account a name.")
        try:
            if id:
                self.run(lambda c: c.execute("UPDATE accounts SET name=? WHERE id=?", (name, id)))
                return id
            return self.run(lambda c: c.execute("INSERT INTO accounts(name) VALUES (?)", (name,)).lastrowid)
        except sqlite3.IntegrityError:
            raise ValueError("You already have an account called %s." % name)

    def set_ot(self, id, ot):
        """The name the game shows as OT on what this character catches and hatches."""
        self.run(lambda c: c.execute("UPDATE accounts SET ot=? WHERE id=?", (str(ot or "").strip()[:40] or None, id)))

    def share_box(self, id, other):
        """Characters on one game login share an Account Box. `other` is one of them, or None for on its own."""
        def write(c):
            logins = {r["id"]: r["login"] or r["id"] for r in c.execute("SELECT id, login FROM accounts")}
            if id not in logins or other is not None and other not in logins:
                raise ValueError("That account is no longer in your list.")
            mates = [k for k, v in logins.items() if v == logins[id] and k != id]
            for k in mates:            # keep the others together, whoever leaves
                c.execute("UPDATE accounts SET login=? WHERE id=?", (min(mates), k))
            login = (min(mates) if other in mates else logins[other]) if other not in (None, id) else id
            c.execute("UPDATE accounts SET login=? WHERE id=?", (login, id))
        self.run(write)

    def delete_account(self, id):
        self.run(lambda c: c.execute("DELETE FROM accounts WHERE id=?", (id,)))

    def missing(self):
        return self.pokemon("IN " + AWAY)

    def pokemon(self, which="NOT IN " + AWAY):
        def read(c):
            out = []
            for r in c.execute("SELECT * FROM pokemon WHERE COALESCE(away, '') %s ORDER BY id" % which):
                d = dict(r)
                d["ivs"], d["moves"] = json.loads(d["ivs"]), json.loads(d["moves"])
                d["evs"] = json.loads(d["evs"]) if d["evs"] else None
                d.update({f: bool(d[f]) for f in FLAGS})
                out.append(d)
            return out
        return self.run(read)

    def clean(self, d):
        s = self.ref.species.get(d.get("species"))
        if not s:
            raise ValueError("Choose a Pokémon from the list.")
        ivs = d.get("ivs") or [None] * 6
        if len(ivs) != 6 or any(v is not None and (type(v) is not int or not 0 <= v <= 31) for v in ivs):
            raise ValueError("IVs are six numbers from 0 to 31.")
        evs = d.get("evs")
        if evs is not None and (type(evs) is not list or len(evs) != 6 or any(type(v) is not int or not 0 <= v <= 252 for v in evs)):
            raise ValueError("EVs are six numbers from 0 to 252.")
        gender = d.get("gender")
        if s["male"] is None:
            gender = "N"
        elif s["male"] in (0, 1):
            gender = "M" if s["male"] else "F"
        elif gender not in ("M", "F"):
            raise ValueError("Choose male or female.")
        if d.get("nature") and d["nature"] not in NATURES:
            raise ValueError("Unknown nature: %s" % d["nature"])
        moves = [m for m in dict.fromkeys(d.get("moves") or []) if m]
        for m in moves:
            if m not in self.ref.moves:
                raise ValueError("Unknown move: %s" % m)
        if len(moves) > 4:
            raise ValueError("A Pokémon knows at most four moves.")
        level = d.get("level")
        if level is not None and (type(level) is not int or not 1 <= level <= 100):
            raise ValueError("Level is a number from 1 to 100.")
        if d.get("raider") and d["raider"] not in RAIDER:
            raise ValueError("Unknown raid setting: %s" % d["raider"])
        ability = d.get("ability") or None
        out = dict(account_id=d.get("account_id"), species=s["name"], gender=gender, nature=d.get("nature") or None,
                   ability=ability, level=level, ivs=json.dumps(ivs), moves=json.dumps(moves),
                   note=str(d.get("note") or "")[:300], evs=json.dumps(evs) if evs else None, raider=d.get("raider") or None,
                   ot=str(d.get("ot") or "").strip()[:40] or None, uid=str(d.get("uid") or "")[:40] or None)
        out.update({f: int(bool(d.get(f))) for f in FLAGS})
        if not s.get("costume"):        # only these species have one
            out["costume"] = 0
        if ability and ability == s["hidden"]:
            out["hidden"] = 1
        return out

    def save_pokemon(self, d, id=None, consumes=()):
        """`consumes` are the parents a bred baby replaces; all or nothing."""
        row = self.clean(d)

        def write(c):
            if not c.execute("SELECT 1 FROM accounts WHERE id=?", (row["account_id"],)).fetchone():
                raise ValueError("Choose which account it's on.")
            for i in consumes:
                if c.execute("DELETE FROM pokemon WHERE id=?", (i,)).rowcount != 1:
                    raise ValueError("One of the parents is no longer in your list. Reload and plan again.")
            if consumes and not row["ot"] and not row["shiny"]:        # whoever hatches it is its OT; a shiny can keep another
                row["ot"] = c.execute("SELECT ot FROM accounts WHERE id=?", (row["account_id"],)).fetchone()["ot"]
            values = [row[f] for f in FIELDS]
            if id:
                c.execute("UPDATE pokemon SET %s WHERE id=?" % ",".join(f + "=?" for f in FIELDS), values + [id])
                return id
            return c.execute("INSERT INTO pokemon(%s) VALUES (%s)" % (
                ",".join(FIELDS), ",".join("?" * len(FIELDS))), values).lastrowid
        return self.run(write)

    def save_many(self, account_id, mons):
        """All of them or none, so a bad row can't leave half a box behind."""
        rows = []
        for i, d in enumerate(mons, 1):
            try:
                rows.append(self.clean(dict(d, account_id=account_id)))
            except ValueError as e:
                raise ValueError("Row %d (%s): %s" % (i, d.get("species") or "unnamed", e))
        try:
            self.run(lambda c: c.executemany("INSERT INTO pokemon(%s) VALUES (%s)" % (
                ",".join(FIELDS), ",".join("?" * len(FIELDS))), [[r[f] for f in FIELDS] for r in rows]))
        except sqlite3.IntegrityError:
            raise ValueError("Choose which account these are on.")

    def save_export(self, account_id, mons, ot=None, gone=()):
        """From the game's export. One with an id is already in the list: it gets the game's details, and keeps the player's own marks and notes."""
        rows = []
        for d in mons:
            try:
                rows.append((d.get("id"), self.clean(dict(d, account_id=account_id))))
            except ValueError as e:
                raise ValueError("%s: %s" % (d.get("species") or "unnamed", e))

        def write(c):
            if not c.execute("SELECT 1 FROM accounts WHERE id=?", (account_id,)).fetchone():
                raise ValueError("Choose which account these are on.")
            for id, r in rows:
                if id:
                    some = ("account_id",) + EXACT
                    if c.execute("UPDATE pokemon SET %s, away=NULL WHERE id=?" % ",".join(f + "=?" for f in some), [r[f] for f in some] + [id]).rowcount != 1:
                        raise ValueError("Your list changed in the meantime. Import the file again.")
                else:
                    c.execute("INSERT INTO pokemon(%s) VALUES (%s)" % (",".join(FIELDS), ",".join("?" * len(FIELDS))), [r[f] for f in FIELDS])
            for id in gone:          # ones the player said they no longer have
                c.execute("DELETE FROM pokemon WHERE id=? AND account_id=?", (id, account_id))
            if ot is not None:
                c.execute("UPDATE accounts SET ot=? WHERE id=?", (str(ot).strip()[:40] or None, account_id))
        self.run(write)

    def save_update(self, account_id, changed, new, away, summary):
        """One export, all or nothing, with what it replaces kept so it can be undone. changed: {id: row}, new: [row], away: {id: why}; rows come from clean()."""
        def write(c):
            touched = list(changed) + list(away)
            before = [dict(c.execute("SELECT * FROM pokemon WHERE id=?", (i,)).fetchone()) for i in touched]
            some = ("account_id",) + EXACT
            for i, r in changed.items():
                c.execute("UPDATE pokemon SET %s, away=NULL WHERE id=?" % ",".join(f + "=?" for f in some), [r[f] for f in some] + [i])
            for i, why in away.items():
                c.execute("UPDATE pokemon SET away=? WHERE id=?", (why, i))
            added = [c.execute("INSERT INTO pokemon(%s) VALUES (%s)" % (",".join(FIELDS), ",".join("?" * len(FIELDS))), [r[f] for f in FIELDS]).lastrowid for r in new]
            id = c.execute("INSERT INTO updates(at, account_id, summary, before, added) VALUES (?,?,?,?,?)",
                           (time.time(), account_id, json.dumps(summary), json.dumps(before), json.dumps(added))).lastrowid
            c.execute("DELETE FROM updates WHERE id<=?", (id - UNDO,))
            return id
        return self.run(write)

    def updates(self):
        return self.run(lambda c: [dict(json.loads(r["summary"]), id=r["id"], at=r["at"], account_id=r["account_id"], undone=bool(r["undone"]))
                                   for r in c.execute("SELECT * FROM updates ORDER BY id DESC LIMIT 10")])

    def undo_update(self, id):
        def write(c):
            r = c.execute("SELECT * FROM updates WHERE undone=0 ORDER BY id DESC LIMIT 1").fetchone()
            if not r or r["id"] != id:
                raise ValueError("Only the newest update can be undone.")
            c.executemany("DELETE FROM pokemon WHERE id=?", [(i,) for i in json.loads(r["added"])])
            names = {x["id"] for x in c.execute("SELECT id FROM accounts")}
            for row in json.loads(r["before"]):
                if row["account_id"] in names:
                    c.execute("INSERT OR REPLACE INTO pokemon(%s) VALUES (%s)" % (",".join(row), ",".join("?" * len(row))), list(row.values()))
            c.execute("UPDATE updates SET undone=1 WHERE id=?", (id,))
        self.run(write)

    def settle_missing(self, ids, still):
        """The player's word on ones that went missing: still theirs, in the Account Box, or no longer theirs."""
        what = "UPDATE pokemon SET away='box'" if still else "DELETE FROM pokemon"
        self.run(lambda c: c.executemany(what + " WHERE id=? AND away IN " + AWAY, [(i,) for i in ids]))

    def meta(self, key):
        r = self.run(lambda c: c.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone())
        return r and r["value"]

    def set_meta(self, key, value):
        self.run(lambda c: c.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, str(value))))

    def delete_pokemon(self, id):
        self.run(lambda c: c.execute("DELETE FROM pokemon WHERE id=?", (id,)))

    def settings(self):
        return self.run(lambda c: {r["key"]: r["value"] for r in c.execute("SELECT * FROM settings")})

    def save_settings(self, d):
        def write(c):
            for k in ("power_item", "everstone", "parent"):
                if k in d:
                    if type(d[k]) is not int or not 0 <= d[k] <= 10_000_000:
                        raise ValueError("Prices are whole numbers.")
                    c.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (k, d[k]))
        self.run(write)
