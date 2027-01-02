"""Keeps the list up to date by itself: every time the player runs the game's
export, the new file is read and compared with what's in the list.

The game gives each Pokemon a number when it's caught or hatched, and it keeps
that number when it levels up, evolves or changes hands. (Checked 28 December
2026: the number holds the moment it was made, and on Pokemon that came from
other players it still matches the date they were caught.) So one that evolved
or moved is recognised for certain, not guessed.

This only reads the file. It never touches the game or makes the export itself:
PokeMMO's rules don't allow programs that control the game.
"""
import sys
import threading
import time

from . import export, game

EVERY, HOMES_EVERY, HOLD, TRIES = 1.5, 60, 6, 5       # seconds, and looks at a file that can't be read before saying so


def whose(found, accounts, pokemon):
    """-> (the account this export is from or None, the likeliest one). Sure only if no other account comes close."""
    uids = {d["uid"] for d in found if d["uid"]}
    size, hits = {a["id"]: 0 for a in accounts}, {a["id"]: 0 for a in accounts}
    for p in pokemon:
        if p["uid"]:
            size[p["account_id"]] += p["away"] is None
            hits[p["account_id"]] += p["uid"] in uids
    order = sorted(hits, key=lambda a: -hits[a])
    if not order or not hits[order[0]]:
        return None, None
    best = order[0]
    # Most of its list has to be there. Many at once from another account may mean that one's file, or a big move.
    sure = hits[best] * 2 >= size[best] and all(hits[a] * 2 < hits[best] and (hits[a] * 2 < size[a] or not hits[a]) for a in order[1:])
    return best if sure else None, best


def bred(ref, missing, babies):
    """Ids of missing ones that were probably the parents of a new baby: one of its family (or Ditto) and a partner."""
    out = set()
    line = lambda p: ref.line(p["species"])
    for b in babies:
        left = [p for p in missing if p["id"] not in out and p["species"] != "Ditto"]
        dittos = [p for p in missing if p["id"] not in out and p["species"] == "Ditto"]
        for mum in sorted((p for p in left if line(p) == ref.line(b["species"])), key=lambda p: p["gender"] != "F"):
            groups = set(ref.species[mum["species"]]["groups"])
            mates = [p for p in left if p is not mum and mum["gender"] == "F" and p["gender"] == "M" and groups & set(ref.species[p["species"]]["groups"])]
            mate = next(iter(mates + dittos), None)
            if mate:
                out |= {mum["id"], mate["id"]}
                break
    return out


def compare(ref, account, found, unread, accounts, pokemon):
    """What this export changes -> (changed {id: draft}, new [draft], away {id: why}, summary)."""
    names, own = {a["id"]: a["name"] for a in accounts}, {a["ot"] for a in accounts if a["ot"]}
    by_uid = {p["uid"]: p for p in pokemon if p["uid"]}
    look = lambda p: (ref.line(p["species"]), p["nature"], tuple(p["ivs"]))
    loose = {}       # added by hand, so without a number: go by family, nature and IVs, in this account only
    for p in pokemon:
        if not p["uid"] and p["account_id"] == account:
            loose.setdefault(look(p), []).append(p)
    changed, new, seen = {}, [], set()
    s = {k: [] for k in ("hatched", "caught", "got", "evolved", "moved", "back", "bred", "gone")}
    s["changed"] = 0
    for d in found:
        p = by_uid.get(d["uid"])
        if not p:
            twins = loose.get(look(d))
            p = twins.pop(0) if twins else None
        if not p:
            new.append(d)
            s["got" if d["ot"] not in own else "hatched" if d["hatched"] else "caught"].append(d["species"])
            continue
        seen.add(p["id"])
        moves = lambda m: sorted(m["moves"])
        differs = any((p[k] or None) != (d[k] or None) for k in ("species", "level", "ability", "nature", "gender", "ivs", "ot", "uid", "hidden", "shiny", "alpha", "costume")) or moves(p) != moves(d) or (p["evs"] or [0] * 6) != d["evs"]
        moved = p["account_id"] != account
        if not (differs or moved or p["away"]):
            continue
        changed[p["id"]] = d
        if p["species"] != d["species"]:
            s["evolved"].append([p["species"], d["species"]])
        if moved:
            s["moved"].append([d["species"], names.get(p["account_id"], "")])
        elif p["away"] in ("gone", "bred"):
            s["back"].append(d["species"])
        elif p["species"] == d["species"] and differs:
            s["changed"] += 1
    # One the app couldn't read is still there. One added by hand may never have been in an export.
    lost = [p for p in pokemon if p["account_id"] == account and p["uid"] and p["away"] is None and p["id"] not in seen and p["uid"] not in unread]
    parents = bred(ref, lost, [d for d in new if d["hatched"] and d["ot"] in own])
    away = {p["id"]: "bred" if p["id"] in parents else "gone" for p in lost}
    for p in lost:
        s[away[p["id"]]].append(p["species"])
    return changed, new, away, s


class Sync:
    def __init__(self, store, ref):
        self.store, self.ref = store, ref
        self.lock = threading.RLock()
        self.version, self.error, self.pending = 0, None, []       # pending: exports whose character isn't clear
        self.last, self.tries, self.held, self.homes, self.homes_at = None, 0, 0, [], None

    def start(self):
        if sys.platform != "emscripten":
            threading.Thread(target=self.run, daemon=True).start()
        return self

    def run(self):
        while True:
            try:
                self.tick()
            except Exception as e:          # a full disk, a locked file: say so and try again
                print("auto update:", repr(e), file=sys.stderr)
                self.error = "The last export couldn't be saved: %s." % str(e).rstrip(".")
            time.sleep(EVERY)

    def hold(self):
        self.held = time.monotonic() + HOLD

    def handled(self, when):
        self.store.set_meta("export", repr(when))

    def ready(self):
        if self.homes_at is None or time.monotonic() - self.homes_at > HOMES_EVERY:
            self.homes, self.homes_at = game.folders(), time.monotonic()
        return export.ready(self.homes)

    def tick(self):
        there = self.ready()
        done = self.store.meta("export")
        if done is None:        # first time here: whatever is lying there may be older than changes made by hand
            return self.handled(there[1] if there else 0)
        if not there or repr(there[1]) == done or time.monotonic() < self.held:
            return
        if there[1] != self.last:       # wait until the game has finished writing it
            self.last, self.tries = there[1], 0
            return
        try:
            r = export.read(there[0], self.ref)
        except export.ExportError as e:
            self.tries += 1
            if self.tries >= TRIES:
                self.error = str(e)
                self.version += 1
                self.handled(there[1])
            return
        with self.lock:
            self.take(r, there[1])
            self.handled(there[1])

    def take(self, r, when):
        self.error = None
        if not r["found"]:
            self.error = "The new export has Pokémon in it, but this app couldn't read any of them. Please report it and send the file along." if r["skipped"] else "The new export has no Pokémon in it. Were you logged in to a character?"
            self.version += 1
            return
        account, best = whose(r["found"], self.store.accounts(), self.everyone())
        if account:
            self.save(account, r)
        else:
            self.pending.append({"key": repr(when), "best": best, "r": r})
            self.version += 1

    def everyone(self):
        return self.store.pokemon() + self.store.missing()

    def save(self, account, r):
        unread, found = set(r["unread"]), []
        rows = {}
        for d in r["found"]:
            try:
                rows[id(d)] = self.store.clean(dict(d, account_id=account))
                found.append(d)
            except ValueError:
                unread.add(d["uid"])
        changed, new, away, summary = compare(self.ref, account, found, unread, self.store.accounts(), self.everyone())
        summary["unread"], summary["total"] = len(unread), len(found)
        self.store.save_update(account, {i: rows[id(d)] for i, d in changed.items()}, [rows[id(d)] for d in new], away, summary)
        self.version += 1

    def status(self):
        with self.lock:
            p = self.pending[0] if self.pending else None
            return {"version": self.version, "error": self.error,
                    "pending": p and {"key": p["key"], "best": p["best"], "count": len(p["r"]["found"]), "names": [n for n, _ in p["r"]["names"][:3]]}}

    def answer(self, key, account=None, name=None):
        """The player says whose export it is: an account, a new one by name, or neither to skip it."""
        with self.lock:
            one = next((p for p in self.pending if p["key"] == key), None)
            if not one:
                raise ValueError("That export was already dealt with.")
            if name:
                account = self.store.save_account(name)
                top, many = (one["r"]["names"] or [("", 0)])[0]
                if many >= len(one["r"]["found"]) * .6:
                    self.store.set_ot(account, top)
            if account:
                if account not in [a["id"] for a in self.store.accounts()]:
                    raise ValueError("Choose which account these are on.")
                self.save(account, one["r"])
            self.pending.remove(one)
            self.version += 1
