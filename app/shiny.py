"""Which of the player's shinies can breed together, and what each pair would give.

Shinies only breed with shinies and the baby is always shiny. Four IVs pass
instead of three: two from the better parent, two that Power items can fix
(either parent's at random without one), and the last two are averaged. That the
game picks those stats evenly is assumed; nobody has published it.
"""
from .planner import can_pair, pair_odds
from .reference import NATURES, POWER, STATS, gift

WORTH = 1.0       # a Power item has to add at least this many IVs on average to be suggested


def averages(a, b, held):
    """Mean IV per stat. `held` = {stat index: the IV a Power item fixes}."""
    n, out = 6 - len(held), []
    for i, (x, y) in enumerate(zip(a["ivs"], b["ivs"])):
        out.append(held[i] if i in held else (2 * max(x, y) + (2 - len(held)) * (x + y) / 2 + 2 * ((x + y) // 2)) / n)
    return out


def best_items(a, b, want, natures=()):
    """-> (score, what a holds, what b holds). With natures wanted, a parent that has one holds an Everstone. None if neither does."""
    tries = [None, *range(6)]
    if natures:
        ways = [("E", j) for j in tries if a["nature"] in natures] + [(i, "E") for i in tries if b["nature"] in natures]
    else:
        ways = [(i, j) for i in tries for j in tries if i is None or i != j]
    best = None
    for i, j in ways:
        held = {k: who["ivs"][k] for who, k in ((a, i), (b, j)) if k not in (None, "E")}
        score = sum(v for k, v in enumerate(averages(a, b, held)) if STATS[k] in want) - WORTH * len(held)
        if best is None or score > best[0] + 1e-9:
            best = (score, i, j)
    return best


def pairs(ref, mons, prices, own_ot, want=STATS, natures=()):
    """-> {pairs: best first, alone: ids that fit none of the others, left: {why: how many}}. own_ot = {account id: its OT name}."""
    want = [s for s in STATS if s in want] or list(STATS)
    left, usable = {}, []
    for p in mons:
        why = ("marked keep" if p.get("keep") else "starter or gift" if gift(p) else "missing IVs" if None in p["ivs"] else
               "can't breed" if not ref.species[p["species"]]["breeds"] else None)
        if why:
            left[why] = left.get(why, 0) + 1
        else:
            usable.append(p)
    out, matched = [], set()
    name = lambda k: "Everstone" if k == "E" else POWER[STATS[k]] if k is not None else None
    mine = lambda p: bool(p.get("ot")) and p["ot"] == own_ot.get(p["account_id"])
    for n, a in enumerate(usable):
        for b in usable[n + 1:]:
            problem, main, other = can_pair(ref, a, b)
            if problem:
                continue
            matched |= {a["id"], b["id"]}
            best = best_items(main, other, want, natures)
            if not best:
                continue
            items = [name(best[1]), name(best[2])]
            r = pair_odds(ref, main, other, *items)
            line = ref.line(main["species"])
            # A changelog of 11 May 2021: an own-OT parent of the baby's own family keeps the OT. Ditto doesn't count.
            keeps = any(mine(p) and p["species"] != "Ditto" and ref.line(p["species"]) == line for p in (main, other))
            total = lambda ivs: sum(v for s, v in zip(STATS, ivs) if s in want)
            mean = [sum(v * p for v, p in d) for d in r["dist"]]
            out.append({"a": main["id"], "b": other["id"], "items": items, "baby": r["baby"], "nature": r["nature"], "hidden": r["hidden"], "alpha": r["alpha"], "costume": r["costume"],
                        "average": [round(v) for v in mean], "range": [[d[-1][0], d[0][0]] for d in r["dist"]], "score": round(total(mean), 1),
                        "before": max(total(main["ivs"]), total(other["ivs"])), "moves": r["egg_moves"],
                        "ot": None if not (main.get("ot") and other.get("ot")) else "keeps" if keeps else "loses" if mine(main) or mine(other) else None,
                        "cost": sum(prices["everstone" if i == "Everstone" else "power_item"] for i in items if i)})
    out.sort(key=lambda r: (-r["score"], r["cost"], r["a"], r["b"]))
    return {"pairs": out, "alone": [p["id"] for p in usable if p["id"] not in matched], "left": left, "usable": len(usable)}


def wanted(nature, raid):
    """A nature, one of the raider choices, or nothing -> the natures that will do."""
    if not nature:
        return ()
    if nature in raid:
        return tuple(raid[nature])
    if nature not in NATURES:
        raise ValueError("Unknown nature.")
    return (nature,)
