"""The "What can I breed?" search, run as a few processes side by side.

Each one tries different ways to share out contested Pokemon, and every line
keeps the best answer any of them found. Results are remembered until the
list, prices or filters change.
"""
import hashlib
import json
import subprocess
import sys
import threading

from . import places
from .reference import FIVE_NATURES, STATS, raider_natures

SEEDS = (7, 1, 2, 3)
SECONDS = 9
# What a role asks for: attackers skip the attack they don't use, raiders need just two stats. Both need a nature that fits.
ROLES = {None: {}}
for _hit, _other in (("atk", "spa"), ("spa", "atk")):
    for _nature in (n for n, side in FIVE_NATURES.items() if side == _hit):
        ROLES[_nature] = {"want": [s for s in STATS if s != _other], "must": [_hit, "spe"], "natures": [_nature]}
    ROLES["raid-" + _hit] = {"want": [_hit, "spe"], "must": [_hit, "spe"], "natures": raider_natures(_hit)}
_lock, _cache, _running = threading.Lock(), {}, []


class Replaced(Exception):
    """A newer request took over."""


def signature(mons, prices, minimum=None, most=None, role=None, costume=False):
    return hashlib.sha256(json.dumps([mons, prices, minimum, most, role, costume], sort_keys=True).encode()).hexdigest()


def overview(mons, prices, minimum, most, seconds=SECONDS, role=None, costume=False):
    key = signature(mons, prices, minimum, most, role, costume)
    with _lock:
        while _running:
            p = _running.pop()
            p.replaced = True
            p.kill()
        if key in _cache:
            return _cache[key]
        job = json.dumps({"mons": mons, "prices": prices, "minimum": minimum, "most": most, "seconds": seconds, "role": role, "costume": costume})
        procs = [subprocess.Popen(places.worker(str(s)), cwd=str(places.ROOT), text=True, **places.HIDDEN,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for s in SEEDS]
        _running.extend(procs)
    outs = [None] * len(procs)

    def talk(i):
        try:
            outs[i] = procs[i].communicate(job)
        except (BrokenPipeError, ValueError):
            pass
    threads = [threading.Thread(target=talk, args=(i,)) for i in range(len(procs))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    with _lock:
        if any(getattr(p, "replaced", False) for p in procs):
            raise Replaced()
        _running[:] = [p for p in _running if p not in procs]
        bad = next((o for p, o in zip(procs, outs) if p.returncode or not o), None)
        if bad is not None:
            raise RuntimeError((bad[1] or "The search stopped early.").strip()[-300:])
        best = {}
        for out, _ in outs:
            for r in json.loads(out):
                if r["line"] not in best or (r["count"], -r["score"]) > (best[r["line"]]["count"], -best[r["line"]]["score"]):
                    best[r["line"]] = r
        rows = sorted(best.values(), key=lambda r: (-(r["count"] > r["have"]), -r["count"], r["steps"], r["line"]))
        if len(_cache) > 12:
            _cache.clear()
        _cache[key] = rows
        return rows


def promised(mons, prices, species, mins, role=None, costume=False):
    """The plan an overview already found for exactly this goal, if any."""
    if not mins or len(set(mins.values())) != 1:
        return None
    level, plans = next(iter(mins.values())), []
    for most in (1, 3, 6, 12, 99):
        for r in _cache.get(signature(mons, prices, level, most, role, costume), ()):
            if r["line"] == species and set(r["stats"]) == set(mins) and r["plan"]:
                plans.append(r["plan"])
    return min(plans, key=lambda p: p["cost"], default=None)


def search(seed):
    """One helper process: the job comes in and the answer goes out as JSON."""
    from .planner import Planner
    from .reference import Reference
    j = json.load(sys.stdin)
    json.dump(Planner(Reference(), j["mons"], j["prices"], None).sweep(j["minimum"], j["most"], j["seconds"], seed, costume=j["costume"], **ROLES[j["role"]]), sys.stdout)


if __name__ == "__main__":
    search(int(sys.argv[1]))
