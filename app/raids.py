"""The raid guides in data/raids.json, checked against the player's own Pokemon.

A build is what a guide asks for. A Pokemon that differs only in things that can still be changed (level,
EVs, moves, evolving, an ordinary ability) needs work. One with other IVs or another nature is off the guide.

The 3 and 4 star event raids name a job for each turn ("Tailwind", "Fire attack") instead of a Pokemon,
so anything that does the job well enough counts.
"""
import json
from collections import Counter
from itertools import permutations

from .places import ROOT
from .reference import NATURES, STATS, gift

RULES = {3: (60, 1), 4: (75, 2), 5: (95, 2), 6: (100, 4)}      # stars: lowest level, how many need the player's own OT
FINE = 30            # where a guide says 31, 30 is as good
NEAR = 25            # and this costs about 1 or 2% of the stat at level 100. Not for Speed, which decides who moves first
RANK = {"picked": 0, "ready": 0, "near": .5, "work": 1, "off": 2}
SHOWN = 6


def load(path=ROOT / "data" / "raids.json"):
    data = json.loads(path.read_text(encoding="utf-8"))
    HITS.update(data["moves"])
    return data["raids"]


HITS = {}            # attacks: power, accuracy, "atk" or "spa", hits every foe
GOOD = 150 * 90 * 1.5 * .75      # an attack worth a turn, at level 60: three quarters of a trained base 75 attacker with a 90-power move of its own type


def ability_when_grown(ref, p, final):
    """The ability it has once evolved: the same place in the new list."""
    s, own = ref.species[p["species"]], p.get("ability")
    if s["name"] == final["name"] or not own:
        return own
    if own == s["hidden"]:
        return final["hidden"]
    return final["abilities"][min(s["abilities"].index(own), len(final["abilities"]) - 1)] if own in s["abilities"] else None


def trained_for(evs, wanted):
    """The guide's EVs, give or take a couple of points that change nothing."""
    return not wanted or any(all(evs[STATS.index(s)] >= v - 7 for s, v in w.items()) for w in wanted)


def check(ref, p, build, level):
    """-> (status, what's off for good, what's left to do), each a list of [kind, details...]"""
    final, off, todo = ref.species[build["species"]], [], []
    for stat, (low, high) in build.get("ivs", {}).items():
        have = p["ivs"][STATS.index(stat)]
        if have is None or have < min(low, FINE) or have > high:
            near = have is not None and low >= FINE and NEAR <= have < low and stat != "spe"      # a lower minimum is an exact one
            off.append(["near" if near else "iv", stat, have, low, high])
    if build.get("nature") and p["nature"] not in build["nature"]:
        off.append(["nature", p["nature"]])
    if build.get("ability"):
        now = ability_when_grown(ref, p, final)
        if now not in build["ability"]:
            normal = [a for a in build["ability"] if a in final["abilities"]]
            if normal or p.get("hidden"):
                todo.append(["ability", (normal or build["ability"])[0]])
            else:
                off.append(["ability", now])
    if p["species"] != final["name"]:
        todo.append(["evolve", final["name"]])
    if (p.get("level") or 0) < level:
        todo.append(["level", level, p.get("level")])
    if not trained_for(p.get("evs") or [0] * 6, build.get("evs")):
        todo.append(["evs"])
    line = ref.line(final["name"])
    for choice in build.get("moves", ()):
        if not set(choice) & set(p["moves"]):
            taught = ref.natural(line, upto=final["name"])
            m = next((m for m in choice if m in taught), choice[0])
            todo.append(["teach" if m in taught else "egg" if m in ref.egg_moves(line) else "learn", m])
    return ("off" if any(o[0] != "near" for o in off) else "work" if todo else "near" if off else "ready"), off, todo


def cost(off, todo):
    """How far it is from the guide: what can't be changed counts most, then the slow jobs."""
    far = sum((o[3] - o[2]) / 50 if o[0] == "near" else 3 if o[0] != "iv" else 1 + abs((o[2] or 0) - (o[3] if (o[2] or 0) < o[3] else o[4])) / 5 for o in off)
    return far * 10 + sum({"egg": 3, "learn": 3, "level": 1 + (t[1] - (t[2] or 0)) / 25 if t[0] == "level" else 0}.get(t[0], 1) for t in todo)


def damage(ref, p, move, level, evs):
    """How hard a move hits at the raid's level. Only good for comparing."""
    s, (power, accuracy, side, _) = ref.species[p["species"]], HITS[move]
    i = STATS.index(side)
    up, down = NATURES.get(p["nature"], (None, None))
    stat = ((2 * s[side] + (p["ivs"][i] or 0) + evs // 4) * level // 100 + 5) * (1.1 if up == side else .9 if down == side else 1)
    if side == "atk" and p.get("ability") in ("Huge Power", "Pure Power"):
        stat *= 2
    many = p.get("ability") == "Skill Link" and move in ("Icicle Spear", "Rock Blast", "Bullet Seed", "Pin Missile", "Tail Slap", "Bone Rush")
    return stat * power * (5 / 3 if many else 1) * accuracy / 100 * (1.5 if ref.move_types[move] in s["types"] else 1)


def suits(ref, mons, job, level):
    """Everything that can do a job, best first: like candidates(), with the move it would use."""
    out = []
    for p in mons:
        s, todo, move = ref.species[p["species"]], [], None
        pace = job.get("pace")
        if pace and (s["stats"][5] < 90 if pace == "fast" else s["stats"][5] > 80):
            continue
        if (p.get("level") or 0) < level:
            todo.append(["level", level, p.get("level")])
        if "attack" in job:
            best, i = 0, None
            for m in p["moves"]:
                if m not in HITS or m not in job.get("use", (m,)) or ref.move_types[m] not in job["attack"] or HITS[m][2] != job.get("side", HITS[m][2]) or job.get("spread") and not HITS[m][3]:
                    continue
                i = STATS.index(HITS[m][2])
                now = damage(ref, p, m, level, (p.get("evs") or [0] * 6)[i])
                if now > best or not move:
                    best, move = now, m
            if not move:
                continue
            good = GOOD * level / 60
            if "use" in job:
                good *= min(1, HITS[move][0] / 90)       # the plan asks for this very move
            if best < good:
                if damage(ref, p, move, level, 252) < good:
                    continue
                todo.append(["train", STATS[STATS.index(HITS[move][2])]])
            far = max(0, 90 - 30 * best / good)
        else:
            if p.get("ability") == job.get("no", 0):
                continue
            move = next((m for m in job["use"] if m in p["moves"]), None)
            if p.get("ability") == job.get("has", 0):
                move, far = p["ability"], 0
            elif move:
                far = 30 if job.get("has") else 20 - s["stats"][5] / 10 - (15 if p.get("ability") == "Prankster" else 0)
            else:
                move = next((m for m in job["use"] if m in ref.natural(ref.line(s["name"]), upto=s["name"])), None) if not todo else None
                if not move:
                    continue
                todo.append(["teach", move])
                far = 40 - s["stats"][5] / 10 - (15 if p.get("ability") == "Prankster" else 0)
        status = "work" if todo else "ready"
        points = far + sum(1 + (t[1] - (t[2] or 0)) if t[0] == "level" else 5 for t in todo)
        out.append({"id": p["id"], "build": 0, "status": status, "off": [], "todo": todo, "key": (RANK[status], points, 0, -sum(v or 0 for v in p["ivs"]), p["id"]),
                    "line": ref.line(p["species"]), "ot": p.get("ot"), "on": p["account_id"], "gift": gift(p), "move": move,
                    "hit": [HITS[move][2], ref.move_types[move]] if "attack" in job else None})
    return sorted(out, key=lambda r: r["key"])


def candidates(ref, mons, slot, level):
    """Everything that fits one place in the team, best first."""
    out = {}
    for i, build in enumerate(slot):
        path, s = set(), ref.species[build["species"]]
        while s:
            path.add(s["name"])
            s = ref.by_id.get(s["from"])
        for p in mons:
            if p["species"] not in path:
                continue
            status, off, todo = check(ref, p, build, level)
            key = (RANK[status], cost(off, todo), i, -sum(v or 0 for v in p["ivs"]), p["id"])
            if p["id"] not in out or key < out[p["id"]]["key"]:
                out[p["id"]] = {"id": p["id"], "build": i, "status": status, "off": off, "todo": todo, "key": key,
                                "line": ref.line(p["species"]), "ot": p.get("ot"), "on": p["account_id"], "gift": gift(p)}
    return sorted(out.values(), key=lambda r: r["key"])


def accept(c):
    """The player chose this one, so its IVs, nature, ability and EVs are fine. Moves and level still have to be there."""
    todo = [t for t in c["todo"] if t[0] != "evs"]
    return dict(c, status="work" if todo else "picked", todo=todo)


def stuck(c, me):
    """A gift can't be traded, so only its own character can use it."""
    return bool(me) and c["gift"] and c["on"] != me["id"]


def quick(slots, me, own, home=5):
    """team() for jobs, where nearly everything fits: the jobs with the fewest candidates choose first."""
    mine = lambda c: bool(me and me["ot"]) and c["ot"] == me["ot"]
    value = lambda c: 1000 * RANK[c["status"]] + c["key"][1] + (home if me and c["on"] != me["id"] else 0)
    way, lines = [None] * len(slots), set()
    ranked = [sorted(((value(c), c["id"], c) for c in found if not stuck(c, me)), key=lambda x: x[:2]) for found in slots]
    for n in sorted(range(len(slots)), key=lambda n: len(slots[n])):
        way[n] = next((c for _, _, c in ranked[n] if c["line"] not in lines), None)
        if way[n]:
            lines.add(way[n]["line"])
    while me and sum(1 for c in way if c and mine(c)) < own:         # swap in one of its own where that costs least
        swaps = [(v - (value(way[n]) if way[n] else 3000), n, i, c) for n in range(len(slots)) if not (way[n] and mine(way[n])) for v, i, c in ranked[n]
                 if mine(c) and c["line"] not in lines - ({way[n]["line"]} if way[n] else set())]
        if not swaps:
            break
        _, n, _, c = min(swaps, key=lambda x: x[:3])
        lines = lines - ({way[n]["line"]} if way[n] else set()) | {c["line"]}
        way[n] = c
    have = sum(1 for c in way if c and mine(c))
    return sum(value(c) if c else 3000 for c in way) + 10000 * max(0, own - have) * bool(me), have, way


def team(slots, me, own, home=5):
    """The best six for a character, one for each place, as (score, how many have its own OT, the six).

    No family can be used twice, and a raid can't be started with too few of the player's own OT, so that comes first.
    `home`: how much a Pokemon already on that character is worth; a trade is easy, so never more than being ready."""
    mine = lambda c: bool(me and me["ot"]) and c["ot"] == me["ot"]
    value = lambda c: 1000 * RANK[c["status"]] + c["key"][1] + c["build"] / 10 + (home if me and c["on"] != me["id"] else 0)
    options = []
    for found in ([c for c in found if not stuck(c, me)] for found in slots):          # the best few of each kind are enough to choose from
        best, seen = [], set()
        for c in sorted(found, key=lambda c: (value(c), not mine(c), c["key"])):
            what = (c["line"], mine(c))
            if what not in seen and len([1 for _, m in seen if m == what[1]]) < 4:
                seen.add(what)
                best.append(c)
        options.append(best + [None])
    count = Counter(line for o in options for line in {c["line"] for c in o if c})
    states = {(frozenset(), 0): (0, ())}         # families that could clash, own OT so far -> the best way there
    for o in options:
        after = {}
        for (lines, n), (points, way) in states.items():
            for c in o:
                if c and c["line"] in lines:
                    continue
                key = (lines | {c["line"]} if c and count[c["line"]] > 1 else lines, min(own, n + bool(c and mine(c))))
                new = points + (3000 if not c else value(c))
                if key not in after or new < after[key][0]:
                    after[key] = (new, way + (c,))
        states = after
    score, way = min(((points + (10000 * (own - n) if me else 0), way) for (_, n), (points, way) in states.items()), key=lambda x: x[0])
    return score, sum(1 for c in way if c and mine(c)), way


def four(positions, people, own, team=team, tries=3):
    """One character for each position and no Pokemon in two teams, so all four can go in together: [(team, who)]"""
    alone = [[team(slots, a, own, 30) for a in people] for slots in positions]
    ways = sorted((sum(alone[n][i][0] for n, i in enumerate(way)), way) for way in permutations(range(len(people)), 4) if len({people[i].get("login", people[i]["id"]) for i in way}) == 4)
    best = None
    for _, way in ways[:tries]:
        def fill(left, used, points, done):          # who gets first pick matters, so every order is tried
            nonlocal best
            if best and points >= best[0]:
                return
            if not left:
                best = (points, done)
                return
            for n in left if tries > 1 else left[:1]:
                t = alone[n][way[n]]
                if any(c and c["id"] in used for c in t[2]):
                    t = team([[c for c in found if c["id"] not in used] for found in positions[n]], people[way[n]], own, 30)
                fill([x for x in left if x != n], used | {c["id"] for c in t[2] if c}, points + t[0], {**done, n: (t, people[way[n]])})
        fill([0, 1, 2, 3], frozenset(), 0, {})
    return [best[1][n] for n in range(4)]


def ideas(ref, mons, slot, taken):
    """Others that already know the move, for a place in the team where the guide's own aren't at hand."""
    build = slot[0]
    if "job" in build:
        return []
    names, out = {b["species"] for b in slot}, []
    strong = {ref.strong.get(m) for choice in build.get("moves", ()) for m in choice} & {"atk", "spa"}
    for p in mons:
        s = ref.species[p["species"]]
        if p["species"] in names or p["id"] in taken or (p.get("level") or 0) < 60 or not all(set(c) & set(p["moves"]) for c in build.get("moves", ())):
            continue
        side = next(iter(strong), None)
        if side and (p["ivs"][STATS.index(side)] or 0) < FINE:
            continue
        own_type = any(ref.move_types.get(m) in s["types"] for m in p["moves"] if any(m in c for c in build["moves"]))
        out.append(((not own_type if side else False, -(ref.power(s, side) if side else p.get("level") or 0), p["id"]), p["id"], s["name"]))
    best = {}
    for _, i, name in sorted(out):
        best.setdefault(name, i)
    return list(best.values())[:4]


PLATES = {"Fire": ("Charcoal", "Flame Plate"), "Water": ("Mystic Water", "Splash Plate"), "Electric": ("Magnet", "Zap Plate"), "Grass": ("Miracle Seed", "Meadow Plate"),
          "Ice": ("Never-Melt Ice", "Icicle Plate"), "Fighting": ("Black Belt", "Fist Plate"), "Poison": ("Poison Barb", "Toxic Plate"), "Ground": ("Soft Sand", "Earth Plate"),
          "Flying": ("Sharp Beak", "Sky Plate"), "Psychic": ("Twisted Spoon", "Mind Plate"), "Bug": ("Silver Powder", "Insect Plate"), "Rock": ("Hard Stone", "Stone Plate"),
          "Ghost": ("Spell Tag", "Spooky Plate"), "Dragon": ("Dragon Fang", "Draco Plate"), "Dark": ("Black Glasses", "Dread Plate"), "Steel": ("Metal Coat", "Iron Plate"), "Normal": ("Silk Scarf",)}
HELPERS = ["Rocky Helmet", "Focus Sash", "Mental Herb", "Lum Berry", "Sitrus Berry", "Leftovers"]
SCREENS, STEALS, SWAPS = {"Light Screen", "Reflect"}, {"Thief", "Covet"}, {"Trick", "Switcheroo"}


def boosts(side, kind):
    """What makes one attack hit harder, best first: (item, how much). Each attacks about once, so a Gem is as good as a Choice item."""
    return [("Choice Band" if side == "atk" else "Choice Specs", 1.5), (kind + " Gem", 1.5), ("Life Orb", 1.3), *((i, 1.2) for i in PLATES[kind]), ("Expert Belt", 1.2)]


def used_move(b, c, p):
    """The move a place in the team is there for."""
    return c and c.get("move") or next((m for o in b.get("moves", ()) for m in o if p and m in p["moves"]), None) or b.get("moves", [[None]])[0][0]


def options(ref, b, c, p):
    """Every item worth browsing for one of the six, best first. The page says what each does and who already holds it."""
    move, asked = used_move(b, c, p), [b[k] for k in ("item", "or_item") if b.get(k)]
    if not move or "job" in b and not c or move in SWAPS:
        found = []
    elif move in STEALS:
        return ["No item"]
    elif move in HITS and ("job" not in b or "attack" in b):
        side = HITS[move][2]
        found = [i for i, _ in boosts(side, ref.move_types[move])] + ["Muscle Band" if side == "atk" else "Wise Glasses", "Choice Scarf", "Focus Sash"]
    else:
        found = ["Light Clay"] * (move in SCREENS) + HELPERS + ["Choice Scarf"]
    return list(dict.fromkeys(i for i in asked + found if i != "Any"))


def speed(ref, p, level):
    up, down = NATURES.get(p["nature"], (None, None))
    return int(((2 * ref.species[p["species"]]["stats"][5] + (p["ivs"][5] or 0) + (p.get("evs") or [0] * 6)[5] // 4) * level // 100 + 5) * (1.1 if up == "spe" else .9 if down == "spe" else 1))


def items(ref, position, way, mons, level, event):
    """An item for each of the six as (item, the guide's one if a teammate already has it). No two can hold the same.

    The guide's items come first, its own first choices before the alternatives. Then the strongest attackers get
    what adds the most damage, also where a guide names no item. A Choice Scarf adds none, so it is only for a job that asks for it or can't outspeed the boss without."""
    out, used, hits, rest = [(None, None)] * len(position), set(), [], []
    builds = [slot[c["build"] if c else 0] for slot, c in zip(position, way)]

    def give(n, item, instead=None):
        out[n] = (item, instead)
        if item not in (None, "Any", "No item"):
            used.add(item)
    for n in sorted(range(len(position)), key=lambda n: bool(way[n] and way[n]["build"])):
        b, c = builds[n], way[n]
        p, asked = mons[c["id"]] if c else None, b.get("item")
        move = used_move(b, c, p) if c else None
        if c and "outspeed" in b and speed(ref, p, level) <= b["outspeed"] < speed(ref, p, level) * 1.5:
            asked = "Choice Scarf"
        if "job" in b and not c or not asked and (not c or move in SWAPS or not event and move not in HITS):
            continue
        if not asked and move in STEALS:
            asked = "No item"                 # it has to have its hands free
        free = next((i for i in (asked, b.get("or_item")) if i and i not in used), None)
        if free:
            give(n, free)
        elif c and move in HITS and ("job" not in b or "attack" in b):
            hits.append((n, damage(ref, p, move, level, 252) * (.01 if b.get("spare") else 1), boosts(HITS[move][2], ref.move_types[move]), asked))
        else:
            rest.append((n, ["Light Clay"] * (move in SCREENS) + HELPERS, asked))
    for _, _, n, item, asked in sorted((-power * (more - 1), k, n, item, asked) for n, power, wish, asked in hits for k, (item, more) in enumerate(wish)):
        if out[n][0] is None and item not in used:
            give(n, item, asked)
    for n, wish, asked in rest:
        give(n, next((i for i in wish if i not in used), None), asked)
    return out


def board(ref, guides, mons, people=(), picks=None, who=None):
    """Every raid with the player's own Pokemon filled in.

    `people` are the characters. With four or more, each position gets its own; `who` asks about one character in every position.
    `picks`: {"raid|strategy|position|place": id}, the player's own choices."""
    picks, out, jobs = picks or {}, [], {}
    by_id = {p["id"]: p for p in mons}
    people = [a for a in people if a["id"] == who] if who else [a for a in people if a["ot"]]
    together = not who and len({a.get("login", a["id"]) for a in people}) > 3
    for r in guides:
        level, own = RULES[r["stars"]]
        own, pick = r.get("own", own), quick if r.get("event") else team
        teams, filled = [], []
        for n, position in enumerate(r["positions"]):
            slots, choose = [], []
            others = {v for k, v in picks.items() if k.startswith("%s|%s|" % (r["name"], r["strategy"])) and not k.startswith("%s|%s|%d|" % (r["name"], r["strategy"], n))} if together else ()
            for k, slot in enumerate(position):
                if "job" in slot[0]:
                    what = json.dumps([level, {x: v for x, v in slot[0].items() if x not in ("note", "item", "outspeed", "spare")}])
                    if what not in jobs:
                        jobs[what] = suits(ref, mons, slot[0], level)
                    found = jobs[what]
                else:
                    found = candidates(ref, mons, slot, level)
                chosen = picks.get("%s|%s|%d|%d" % (r["name"], r["strategy"], n, k))
                found = [accept(c) if c["id"] == chosen else c for c in found]
                slots.append(found)
                choose.append([c for c in found if c["id"] == chosen] or [c for c in found if c["id"] not in others])
            filled.append((slots, choose))
        if together:
            best = four([choose for _, choose in filled], people, own, pick, 1 if r.get("event") else 3)
        else:
            best = [min([(pick(choose, a, own), a) for a in people] or [(pick(choose, None, own), None)], key=lambda t: t[0][0]) for _, choose in filled]
        for position, (slots, _), ((_, have, way), me) in zip(r["positions"], filled, best):
            places = []
            held = items(ref, position, way, by_id, level, r.get("event"))
            for slot, found, use, (item, instead) in zip(position, slots, way, held):
                show = found[:SHOWN]
                if me and me["ot"]:          # always offer some with the right OT
                    show += [c for c in found[SHOWN:] if c["ot"] == me["ot"]][:3]
                if use and all(c["id"] != use["id"] for c in show):
                    show = [use] + show
                places.append({"use": use and use["id"], "item": item, "instead": instead,
                               "options": options(ref, slot[use["build"] if use else 0], use, use and by_id[use["id"]]), "more": len(found) - len(show), "ideas": ideas(ref, mons, slot, {c["id"] for c in found}),
                               "found": [{k: c[k] for k in ("id", "build", "status", "off", "todo", "move", "hit") if k in c} for c in show]})
            teams.append({"who": me and me["id"], "own": have, "places": places})
        out.append(dict(r, level=level, own=own, teams=teams, together=together))
    return out
