"""The raid guides in data/raids.json, checked against the player's own Pokemon.

A build is what a guide asks for. A Pokemon that differs only in things that can still be changed (level,
EVs, moves, evolving, its ability, a legendary's nature and IVs) needs work. Any other one with other IVs or another nature is off the guide.

The 3 and 4 star event raids name a job for each turn ("Tailwind", "Fire attack") instead of a Pokemon,
so anything that does the job well enough counts.
"""
import json
from collections import Counter
from itertools import combinations, permutations

from .places import ROOT
from .reference import NATURES, STATS, gift

RULES = {3: (60, 1), 4: (75, 2), 5: (95, 2), 6: (100, 4)}      # stars: lowest level, how many need the player's own OT
TOP = {60: 65, 75: 80}         # a raid's lowest level -> the level it lowers stronger Pokemon to. Seen in a 4-star raid; two guides say 65 for 3-star ones
BOSS = {60: 60, 75: 80, 95: 100, 100: 100}         # and its boss's own level: the Speeds in the guides fit these within 4
FINE = 30            # where a guide says 31, 30 is as good
NEAR = 25            # and this costs about 1 or 2% of the stat at level 100. Not for Speed, which decides who moves first
RANK = {"picked": 0, "ready": 0, "near": .5, "work": 1, "off": 2}
SHOWN = 6


def load(path=ROOT / "data" / "raids.json"):
    data = json.loads(path.read_text(encoding="utf-8"))
    HITS.update(data["moves"])
    return data["raids"]


HITS = {}            # attacks: power, accuracy, "atk" or "spa", hits every foe
GOOD = 150 * 90 * 1.5 * .75      # an attack worth a turn if fully trained, at level 60: three quarters of a trained base 75 attacker with a 90-power move of its own type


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


# An Ability Patch of their type unlocks their hidden ability. There's none for Torchic.
STARTERS = ("Bulbasaur", "Chikorita", "Treecko", "Turtwig", "Snivy", "Charmander", "Cyndaquil", "Chimchar", "Tepig", "Squirtle", "Totodile", "Mudkip", "Piplup", "Oshawott")


def unlocks(ref, species, families):
    """What gives this one a hidden ability it doesn't have: a patch for a starter, or a pearl if another of its family has the ability.
    `families`: the lines of which the player has one with its hidden ability."""
    line = ref.line(species)
    first = ref.by_id[line]
    return f"Ability Patch ({first['types'][0]})" if first["name"] in STARTERS else "Prismatic Pearl" if line in families else None


def stat_at(ref, p, species, i, ev):
    """A stat at level 100 with that many EVs, once it's evolved into `species`."""
    raw = 2 * ref.species[species]["stats"][i] + (p["ivs"][i] or 0) + ev // 4
    up, down = NATURES.get(p["nature"], (None, None))
    return raw + 110 if i == 0 else int((raw + 5) * (11 if STATS[i] == up else 9 if STATS[i] == down else 10) / 10 + 1e-9)


def spread(ref, p, species, wanted):
    """The EVs that bring it to the final stats a guide asks for, as near to its present ones as possible. None if no EVs do.
    `wanted`: {stat: [lowest, highest]}. A point or two too few is as good, except in Speed, which decides who moves first."""
    now, least, most = list(p.get("evs") or [0] * 6), [0] * 6, [252] * 6
    if None in p["ivs"]:
        return None
    for stat, (low, high) in wanted.items():
        i = STATS.index(stat)
        fits = [e for e in range(0, 253, 4) if (low is None or stat_at(ref, p, species, i, e) >= low - 2 * (stat != "spe")) and (high is None or stat_at(ref, p, species, i, e) <= high)]
        if not fits:
            return None
        least[i], most[i] = fits[0], fits[-1]
        exact = [e for e in fits if low is None or stat_at(ref, p, species, i, e) >= low]
        if exact and now[i] < least[i]:          # if it gets EVs anyway, then enough for the full number
            least[i] = exact[0]
    if sum(least) > 510:
        return None
    if all(a <= e < b + 4 for a, e, b in zip(least, now, most)):
        return now
    out = [min(max(e, a), b) for a, e, b in zip(least, now, most)]
    for i in sorted(range(6), key=lambda i: STATS[i] in wanted):          # EVs in stats nobody asked about go first
        out[i] -= min(max(0, sum(out) - 510), out[i] - least[i])
    for i in (1, 3):          # what's left over makes its attack stronger
        if wanted.get(STATS[i], [None])[0] is not None:
            out[i] += min(most[i] - out[i], (510 - sum(out)) // 4 * 4)
    return out


def as_written(p, build):
    """Exactly the IVs, nature and EVs in the guide's example."""
    now = p.get("evs") or [0] * 6
    return (all(v is not None and low <= v <= high for v, (low, high) in ((p["ivs"][STATS.index(s)], r) for s, r in build.get("ivs", {}).items())) and p["nature"] in (build.get("nature") or [p["nature"]])
            and any(wanted and all(abs(have - wanted.get(s, 0)) < 8 for s, have in zip(STATS, now)) for wanted in build.get("evs") or ()))


def check(ref, p, build, level, families=()):
    """-> (status, what's off for good, what's left to do), each a list of [kind, details...]"""
    final, off, todo = ref.species[build["species"]], [], []
    limits = build.get("limits") if ability_when_grown(ref, p, final) != build.get("or_ability", 0) else None
    if "stats" in build and as_written(p, build):          # the guide's own example is fine, even where its table asks for a few points more
        build = {k: v for k, v in build.items() if k != "stats"}
    evs = spread(ref, p, final["name"], build["stats"]) if "stats" in build else None
    if evs:          # it has or can get the guide's final stats, so its IVs and nature don't matter
        if evs != list(p.get("evs") or [0] * 6):
            todo.append(["spread", dict(zip(STATS, evs)), sum(abs(a - b) for a, b in zip(evs, p.get("evs") or [0] * 6))])
        build = {k: v for k, v in build.items() if k not in ("ivs", "nature", "evs", "no_evs")}
        limits = None
    elif limits:
        new = spread(ref, p, final["name"], limits)
        wrong = [[s, stat_at(ref, p, final["name"], STATS.index(s), (p.get("evs") or [0] * 6)[STATS.index(s)]), *limits[s]] for s in limits]
        wrong = [w for w in wrong if w[2] is not None and w[1] < w[2] - 2 * (w[0] != "spe") or w[3] is not None and w[1] > w[3]]
        if new is None and p["species"] in LEGENDS and (build.get("nature") or build.get("ivs")):
            pass          # the items that give it the guide's IVs and nature also bring it there
        elif new is None:          # no EVs bring it there
            off += [["stat", *w] for w in wrong]
        else:
            todo += [["stat", *w, new[STATS.index(w[0])]] for w in wrong]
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
                item = unlocks(ref, p["species"], families)
                if item:
                    todo.append(["unlock", build["ability"][0], item])
                else:
                    off.append(["ability", now])
    if p["species"] in LEGENDS:             # items change these, so they're a job and not a fault
        ivs = [o[1] for o in off if o[0] in ("iv", "near")]
        points = sum(o[3] - (o[2] or 0) if (o[2] or 0) < o[3] else o[2] - o[4] for o in off if o[0] in ("iv", "near"))
        if any(o[0] == "iv" for o in off):
            todo.append(["ivs", LEGENDS[p["species"]], points, *ivs])
            off = [o for o in off if o[0] not in ("iv", "near")]
        if any(o[0] == "nature" for o in off):
            todo.append(["herb", p["nature"]])
            off = [o for o in off if o[0] != "nature"]
    if p["species"] != final["name"]:
        todo.append(["evolve", final["name"]])
    level = build.get("level", level)          # a Prankster helper moves first at any level the raid lets in
    if (p.get("level") or 0) < level:
        todo.append(["level", level, p.get("level")])
    if not trained_for(p.get("evs") or [0] * 6, build.get("evs")):
        todo.append(["evs"])
    wrong = [s for s in build.get("no_evs", ()) if (p.get("evs") or [0] * 6)[STATS.index(s)] >= 4]
    if wrong:                   # the guide wants none there
        todo.append(["drop", *wrong])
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
    moved = sum(o[0] == "stat" for o in todo) * 2 + sum(t[2] for t in todo if t[0] == "spread") / 80
    return far * 10 + moved + sum({"egg": 3, "learn": 3, "herb": 4, "ivs": 4 + t[2] / 5 if t[0] == "ivs" else 0, "unlock": 4 if "Patch" in str(t[-1]) else 8, "evs": 5, "level": 1 + (t[1] - (t[2] or 0)) / 8 if t[0] == "level" else 0}.get(t[0], 1) for t in todo)


CUTS = ("Sacred Sword", "Psycho Cut", "Leaf Blade", "X-Scissor", "Night Slash", "Slash")          # Sharpness makes these 50% stronger
SEVERAL = ("Icicle Spear", "Rock Blast", "Bullet Seed", "Pin Missile", "Tail Slap", "Bone Rush")          # they hit 2 to 5 times, 3 on average


def inside(p, level):
    """Its level during the raid, where `level` is the lowest one allowed."""
    return min(TOP.get(level, 100), max(level, p.get("level") or 0))


def kind(ref, move, helped=None):
    """An attack's type. Weather Ball's goes by the weather: a job only counts on it in snow, and the one guide that names it outright is a rain team."""
    if move == "Weather Ball":
        return "Water" if helped is None else "Ice" if "Snow" in helped else None
    return ref.move_types[move]


def damage(ref, p, move, level, evs, helped=None):
    """How hard a move hits at the raid's level. Only good for comparing."""
    s, (power, accuracy, side, _) = ref.species[p["species"]], HITS[move]
    i = STATS.index(side)
    up, down = NATURES.get(p["nature"], (None, None))
    stat = ((2 * s[side] + (p["ivs"][i] or 0) + evs // 4) * level // 100 + 5) * (1.1 if up == side else .9 if down == side else 1)
    if side == "atk" and p.get("ability") in ("Huge Power", "Pure Power"):
        stat *= 2
    if p.get("ability") == "Sharpness" and move in CUTS:
        stat *= 1.5
    many = p.get("ability") == "Skill Link" and move in SEVERAL
    return stat * power * (5 / 3 if many else 1) * accuracy / 100 * (1.5 if kind(ref, move, helped) in s["types"] else 1)


# What each type hits twice as hard, and half as hard or not at all. Before Fairy, as in PokeMMO.
STRONG = {"Normal": "", "Fire": "Grass Ice Bug Steel", "Water": "Fire Ground Rock", "Electric": "Water Flying", "Grass": "Water Ground Rock", "Ice": "Grass Ground Flying Dragon", "Fighting": "Normal Ice Rock Dark Steel",
          "Poison": "Grass", "Ground": "Fire Electric Poison Rock Steel", "Flying": "Grass Fighting Bug", "Psychic": "Fighting Poison", "Bug": "Grass Psychic Dark", "Rock": "Fire Ice Flying Bug", "Ghost": "Psychic Ghost",
          "Dragon": "Dragon", "Dark": "Psychic Ghost", "Steel": "Ice Rock"}
SOFT = {"Normal": "Rock Steel Ghost", "Fire": "Fire Water Rock Dragon", "Water": "Water Grass Dragon", "Electric": "Electric Grass Dragon Ground", "Grass": "Fire Grass Poison Flying Bug Dragon Steel", "Ice": "Fire Water Ice Steel",
        "Fighting": "Poison Flying Psychic Bug Ghost", "Poison": "Poison Ground Rock Ghost Steel", "Ground": "Grass Bug Flying", "Flying": "Electric Rock Steel", "Psychic": "Psychic Steel Dark", "Bug": "Fire Fighting Poison Flying Ghost Steel",
        "Rock": "Fighting Ground Steel", "Ghost": "Dark Steel Normal", "Dragon": "Steel", "Dark": "Fighting Dark Steel", "Steel": "Fire Water Electric Steel"}


def hurts(attack, types, flipped=False):
    """How hard a type hits the boss: 4, 2, 1, .5 or .25. `flipped`: the boss has turned the type chart around."""
    n = sum((t in STRONG[attack].split()) - (t in SOFT[attack].split()) for t in types)
    return 2.0 ** (-n if flipped else n)


def takes(ref, r, turn, types):
    """What the boss does to each kind of attack on this turn, as shares of the best one this job can use: {"atk", "spa", "types"}.

    Counts its own Defense and Sp. Def, and what it has done by then. In the guides' data: `takes` is a shield for one side, like Reflect or Calm Mind,
    `swap` the turns where its two defenses are swapped and `flip` those where the type chart is turned around."""
    boss = ref.species[r["name"]]
    wall = [2 * boss["stats"][i] + 36 for i in (2, 4)]
    if turn + 1 in r.get("swap", ()):
        wall.reverse()
    hit = [r.get("takes", {}).get(side, [1] * (turn + 1))[turn] / w for side, w in zip(("atk", "spa"), wall)]
    kinds = {t: hurts(t, boss["types"], turn + 1 in r.get("flip", ())) for t in types}
    return {"atk": round(hit[0] / max(hit), 2), "spa": round(hit[1] / max(hit), 2), "types": {t: n / max(kinds.values()) for t, n in kinds.items()}}


TRAINED = 200        # EVs in the attacking stat that make it a trained attacker
HURTS_FRIENDS = {"Earthquake", "Surf", "Discharge", "Lava Plume", "Sludge Wave", "Searing Shot", "Explosion", "Self-Destruct"}
TYPICAL = 150        # Speed of an event boss whose guide gives none: the known ones are 110 to 188


def chance(p, move, helped=()):
    """How often an attack hits, in percent. `helped`: what the team has going, see helps()."""
    accuracy, side, ability = HITS[move][1], HITS[move][2], p.get("ability")
    if ability == "No Guard" or "Rain" in helped and move in ("Thunder", "Hurricane") or "Snow" in helped and move == "Blizzard":
        return 100
    more = (5 / 3 if "Sweet Scent" in helped else 1) * (5 / 3 if "Gravity" in helped else 1)          # Sweet Scent takes 2 stages of Evasion in PokeMMO
    return min(100, round(accuracy * more * (1.3 if ability == "Compound Eyes" else .8 if ability == "Hustle" and side == "atk" else 1)))


def helps(rows, turn):
    """What still helps the team hit on this turn. Haze clears Sweet Scent, Gravity lasts 5 turns with the one it's used in."""
    scent = False
    for row in rows[:turn]:
        scent = "Sweet Scent" in row[:4] or scent and "Haze" not in row[:4]
    return [x for x, on in (("Sweet Scent", scent and "Haze" not in rows[turn][:4]), ("Gravity", any("Gravity" in row[:4] for row in rows[max(0, turn - 4):turn])),
                            ("Rain", any("Rain" in row[:4] for row in rows[:turn + 1]))) if on]


def safer(ref, p, move, job):
    """A move it could learn that never misses and does nearly the same damage on average. Only a tip: the plan uses what it knows."""
    power, _, side, many = HITS[move]
    s = ref.species[p["species"]]
    fits = [m for m in ref.natural(ref.line(s["name"]), upto=s["name"]) if m in HITS and m != move and chance(p, m) == 100 and HITS[m][2:] == HITS[move][2:] and ref.move_types[m] == ref.move_types[move]
            and m in job.get("use", (m,)) and m not in ("Eruption", "Water Spout", "Weather Ball") and HITS[m][0] >= .9 * power * chance(p, move) / 100]
    return max(fits, key=lambda m: (HITS[m][0], m), default=None)


def worth(ref, p, move, job, level):
    """What an attack is really worth in this turn: its damage, less if it can miss, the boss moves first or it's weaker with several targets."""
    side = HITS[move][2]
    hit = damage(ref, p, move, inside(p, level), (p.get("evs") or [0] * 6)[STATS.index(side)], job.get("helped", ()))
    hit *= (chance(p, move, job.get("helped", ())) / 100) ** 2 / (HITS[move][1] / 100)          # counted twice: a miss costs the whole turn, and most only get one
    if "takes" in job:          # its defenses and weaknesses on this turn
        hit *= job["takes"][side] * job["takes"]["types"].get(kind(ref, move, job.get("helped", ())), 1)
    if HITS[move][3] and not job.get("spread"):
        hit *= .6 if move in HURTS_FRIENDS else .75
    if job.get("raised") and side == "atk":          # the boss has +2 Defense, and only Sacred Sword doesn't care
        hit *= 1 if move == "Sacred Sword" else .5
    mine, beat = speed(ref, p, inside(p, level)) * (1.5 if job.get("scarf") else 1), job.get("beat", 0)
    if beat and (mine >= beat if job.get("pace") == "slow" else mine <= beat):
        hit *= .45 if move in ("Eruption", "Water Spout") else .7        # those two need full HP
    if mine <= job.get("safe", 0):
        hit *= .5           # fast enough, but not if a Haze or the boss's timing goes wrong
    return hit


def better(ref, p, move, wish):
    """What would make one of the guide's own Pokemon hit harder in this place. It can go in without."""
    s, out = ref.species[p["species"]], []
    if p.get("ability") != wish.get("ability", p.get("ability")):
        out.append(["ability", wish["ability"]])
    if move != wish["move"]:
        out.append(["teach", wish["move"]])
    return out


def raised_for(p, side):
    """What makes it a bad attacker on this side, for good: its nature or its IV."""
    up, down = NATURES.get(p["nature"], (None, None))
    iv, off = p["ivs"][STATS.index(side)], []
    if down == side or up not in (side, "spe"):
        off.append(["nature", p["nature"]])
    if iv is None or iv < FINE:
        off.append(["near" if iv is not None and iv >= NEAR else "iv", side, iv, FINE, 31])
    return off


# The legendaries a player can keep, and what changes their IVs, one point for each item. Nature Herbs change their nature.
LEGENDS = {**dict.fromkeys(("Articuno", "Zapdos", "Moltres"), "Elemental Orbs"), **dict.fromkeys(("Raikou", "Entei", "Suicune"), "Rainbow Quills"),
           "Heatran": "Magma Stones", "Cresselia": "Lunar Wings", **dict.fromkeys(("Cobalion", "Terrakion", "Virizion"), "Plumes of Feathers"),
           "Meloetta": "Relic Notes", "Jirachi": "Blank Wish Tags", "Darkrai": "Dream Essences", "Shaymin": "Gracideas"}


def worth_training(p, side):
    """The player's rule for what gets levels and EVs: one of Adamant, Lonely and Naughty or Modest, Mild and Rash, with 30+ in that attack and in Speed.
    A legendary's IVs can be changed, so only its nature counts here."""
    up, down = NATURES.get(p["nature"], (None, None))
    return up == side and down != "spe" and (p["species"] in LEGENDS or (p["ivs"][STATS.index(side)] or 0) >= FINE and (p["ivs"][5] or 0) >= FINE)


def suits(ref, mons, job, level):
    """Everything that can do a job, best first: like candidates(), with the move it would use.

    An attacker is ready only if it was raised for that side: nature, IV and EVs. Strong moves alone don't make one.
    `first`: the Pokemon the guide itself uses. Those raised for it come before all others, even if they still need levels or the move."""
    out = []
    for p in mons:
        s, off, todo, move = ref.species[p["species"]], [], [], None
        wish = next((w for w in job.get("first", ()) if w["species"] == s["name"]), None)
        pace, prankster = job.get("pace"), p.get("ability") == "Prankster"
        if pace and (s["stats"][5] < 90 if pace == "fast" else s["stats"][5] > 80):
            continue
        if (p.get("level") or 0) < level:
            todo.append(["level", level, p.get("level")])
        if "attack" in job:
            ways = []
            for m in p["moves"]:
                if m not in HITS or m not in job.get("use", (m,)) or kind(ref, m, job.get("helped", ())) not in job["attack"] or HITS[m][2] != job.get("side", HITS[m][2]) or job.get("spread") and not HITS[m][3]:
                    continue
                good = GOOD * level / 60 * (min(1, HITS[m][0] / 90) if "use" in job else 1)       # or the plan asks for this very move
                if damage(ref, p, m, level, 252, job.get("helped", ())) >= good:
                    ways.append((sum(o[0] != "near" for o in raised_for(p, HITS[m][2])), -worth(ref, p, m, job, level), m))
            if not ways and wish and wish["move"] in ref.natural(ref.line(s["name"]), upto=s["name"]):
                ways.append((0, -worth(ref, p, wish["move"], job, level), wish["move"]))
                if wish["move"] not in p["moves"]:          # it may know the guide's move and just not be a great user of it
                    todo.append(["teach", wish["move"]])
            if not ways:
                continue
            _, far, move = min(ways)          # still minus what it's worth. Compared with the best one below
            side = HITS[move][2]
            off = raised_for(p, side)
            plain = wish and wish.get("plain")          # hits hard enough with a plain nature or IV ("trained"), or even without EVs ("as is")
            if plain and NATURES.get(p["nature"], (None, None))[1] != side:
                off = []
            if (p.get("evs") or [0] * 6)[STATS.index(side)] < TRAINED and plain != "as is":
                todo.append(["train", side])
        else:
            if p.get("ability") == job.get("no", 0):
                continue
            late = 15 + 100 * ("Tailwind" in job["use"])        # Tailwind has to be up before anyone else moves
            move = next((m for m in job["use"] if m in p["moves"]), None)
            if p.get("ability") == job.get("has", 0):
                move, far = p["ability"], 0
            elif move:
                far = 30 if job.get("has") else 20 - s["stats"][5] / 10 + (0 if prankster else late)
            else:
                move = next((m for m in job["use"] if m in ref.natural(ref.line(s["name"]), upto=s["name"])), None) if not todo else None
                if not move:
                    continue
                todo.append(["teach", move])
                far = 40 - s["stats"][5] / 10 + (0 if prankster else late)
        if "attack" in job and pace != "slow" and todo and todo[0][0] == "level":          # while levelling it, far enough to move before the boss
            todo[0][1] = next((n for n in range(level, min(TOP.get(level, 100), level + 10) + 1) if speed(ref, p, n) > job.get("beat", 0)), level)
        status = "off" if any(o[0] != "near" for o in off) else "work" if todo else "near" if off else "ready"
        poor = "attack" in job and any(x[0] in ("level", "train") for x in todo) and not worth_training(p, HITS[move][2])          # only if there's nothing else
        out.append({"id": p["id"], "build": 0, "poor": poor, "first": bool(wish and status != "off" and (move == wish["move"] or wish.get("any"))), "better": better(ref, p, move, wish) if wish and status != "off" else [], "status": status, "off": off, "todo": todo, "key": far,
                    "line": ref.line(p["species"]), "ot": p.get("ot"), "on": p["account_id"], "gift": gift(p), "move": move,
                    "hit": [HITS[move][2], kind(ref, move, job.get("helped", ()))] if "attack" in job else None, "chance": chance(p, move, job.get("helped", ())) if "attack" in job else None,
                    "safer": safer(ref, p, move, job) if "attack" in job and chance(p, move, job.get("helped", ())) < 100 else None, "ivs": sum(v or 0 for v in p["ivs"])})
    best = min((c["key"] for c in out if c["status"] in ("ready", "near")), default=min((c["key"] for c in out), default=0)) if "attack" in job else 0
    for c in out:
        far = 200 * (1 - c["key"] / best) if best else c["key"]
        points = far * (.25 if c["first"] else 1) + 100 * len(c["off"]) * (c["status"] == "off") + sum(1 + (t[1] - (t[2] or 0)) if t[0] == "level" else 5 for t in c["todo"])
        points *= job.get("light", 1)          # the place where one that isn't finished yet hurts least
        rank = 5 if c.pop("poor") else 0 if c["first"] else RANK["ready" if c["status"] == "near" else c["status"]] + (.5 if job.get("first") else 0)
        c["key"] = (rank, points, 0, -c.pop("ivs"), c["id"])          # an IV of 27 is already in the damage
    return sorted(out, key=lambda r: r["key"])


def candidates(ref, mons, slot, level):
    """Everything that fits one place in the team, best first."""
    out, families = {}, {ref.line(p["species"]) for p in mons if p.get("hidden")}
    for i, build in enumerate(slot):
        path, s = set(), ref.species[build["species"]]
        while s:
            path.add(s["name"])
            s = ref.by_id.get(s["from"])
        for p in mons:
            if p["species"] not in path:
                continue
            status, off, todo = check(ref, p, build, level, families)
            key = (RANK[status], cost(off, todo), i, -sum(v or 0 for v in p["ivs"]), p["id"])
            if p["id"] not in out or key < out[p["id"]]["key"]:
                out[p["id"]] = {"id": p["id"], "build": i, "status": status, "off": off, "todo": todo, "key": key,
                                "line": ref.line(p["species"]), "ot": p.get("ot"), "on": p["account_id"], "gift": gift(p)}
    return sorted(out.values(), key=lambda r: r["key"])


def accept(c):
    """The player chose this one, so its IVs, nature, ability and EVs are fine. Moves and level still have to be there."""
    todo = [t for t in c["todo"] if t[0] not in ("evs", "drop", "unlock", "ivs", "herb", "spread", "stat")]
    status = "work" if todo else "picked"
    return dict(c, status=status, todo=todo, key=(RANK[status], *c["key"][1:]))


def stuck(c, me):
    """A gift can't be traded, so only its own character can use it."""
    return bool(me) and c["gift"] and c["on"] != me["id"]


def quick(slots, me, own, home=8):
    """team() for jobs, where nearly everything fits: the jobs with the fewest candidates choose first, or a support job if that ends better."""
    mine = lambda c: bool(me and me["ot"]) and c["ot"] == me["ot"]
    value = lambda c: 1000 * c["key"][0] + c["key"][1] + (home if me and c["on"] != me["id"] else 0)
    ranked = [sorted(((value(c), c["id"], c) for c in found if not stuck(c, me)), key=lambda x: x[:2]) for found in slots]
    few, best = sorted(range(len(slots)), key=lambda n: len(slots[n])), None
    for first in few[:1] + [n for n in few[1:] if slots[n] and not slots[n][0]["hit"]]:
        way, lines = [None] * len(slots), set()
        for n in [first] + [n for n in few if n != first]:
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
        points = sum(value(c) if c else 3000 for c in way) + 10000 * max(0, own - have) * bool(me)
        if not best or points < best[0]:
            best = points, have, way
    return best or (0, 0, [])


def team(slots, me, own, home=5):
    """The best six for a character, one for each place, as (score, how many have its own OT, the six).

    No family can be used twice, and a raid can't be started with too few of the player's own OT, so that comes first.
    `home`: how much a Pokemon already on that character is worth; a trade is easy, so never more than being ready."""
    mine = lambda c: bool(me and me["ot"]) and c["ot"] == me["ot"]
    trade = lambda c: 0 if not me or c["on"] == me["id"] else home / 2 if mine(c) else home          # one going back to its own trainer was made for that team
    value = lambda c: 1000 * RANK[c["status"]] + c["key"][1] + c["build"] / 10 + trade(c)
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


def stay(teams, positions, own, home):
    """Trade places between the four teams wherever that ends better, so what a character already holds stays there."""
    byid = [[{c["id"]: c for c in found} for found in slots] for slots in positions]
    ways, people = [list(t[2]) for t, _ in teams], [a for _, a in teams]
    mine = lambda c, n: c["ot"] == people[n]["ot"]
    value = lambda c, n: 1000 * c["key"][0] + c["key"][1] + (home if c["on"] != people[n]["id"] else 0)

    def fits(n):
        team = [c for c in ways[n] if c]
        return len({c["line"] for c in team}) == len(team) and not any(stuck(c, people[n]) for c in team)
    places = [(n, k) for n in range(4) for k in range(len(ways[n]))]
    better = True
    while better:
        better = False
        for i, (n, k) in enumerate(places):
            for m, j in places[i + 1:]:
                a, b = ways[n][k], ways[m][j]
                if not a or not b or b["id"] not in byid[n][k] or a["id"] not in byid[m][j]:
                    continue
                to_n, to_m = byid[n][k][b["id"]], byid[m][j][a["id"]]
                if value(to_n, n) + value(to_m, m) >= value(a, n) + value(b, m) - .001:
                    continue
                had = [min(own, sum(1 for c in ways[x] if c and mine(c, x))) for x in (n, m)]
                ways[n][k], ways[m][j] = to_n, to_m
                if fits(n) and fits(m) and all(sum(1 for c in ways[x] if c and mine(c, x)) >= h for x, h in zip((n, m), had)):
                    better = True
                else:
                    ways[n][k], ways[m][j] = a, b
    return [((t[0], sum(1 for c in way if c and mine(c, n)), way), a) for n, ((t, a), way) in enumerate(zip(teams, ways))]


def keep_legal(found, chosen, me, own, pick):
    """The player's own choices for one position, without those that would leave it short of own-OT Pokemon: the game refuses such a team.

    `found`: who fits each place. `chosen`: {place: candidate}. As few as possible are left out."""
    def with_(kept):
        return pick([[chosen[k]] if k in kept else f for k, f in enumerate(found)], me, own)
    need = min(own, with_(())[1]) if chosen else 0
    for n in range(len(chosen), 0, -1):
        ways = [(t[0], kept) for kept in combinations(sorted(chosen), n) for t in [with_(kept)] if t[1] >= need]
        if ways:
            return {k: chosen[k] for k in min(ways)[1]}
    return {}


def four(positions, people, own, team=team, tries=3, home=20, seats=None):
    """One character for each position and no Pokemon in two teams, so all four can go in together: [(team, who)]

    `seats`: {position: character id}, for positions that already have theirs."""
    alone = [[team(slots, a, own, home) for a in people] for slots in positions]
    ways = sorted((sum(alone[n][i][0] for n, i in enumerate(way)), way) for way in permutations(range(len(people)), 4) if len({people[i].get("login", people[i]["id"]) for i in way}) == 4)
    ways = [w for w in ways if all(people[w[1][n]]["id"] == i for n, i in (seats or {}).items())] or ways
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
                    t = team([[c for c in found if c["id"] not in used] for found in positions[n]], people[way[n]], own, home)
                fill([x for x in left if x != n], used | {c["id"] for c in t[2] if c}, points + t[0], {**done, n: (t, people[way[n]])})
        fill([0, 1, 2, 3], frozenset(), 0, {})
    teams = [best[1][n] for n in range(4)]
    return stay(teams, positions, own, home) if team is quick else teams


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


GEMS_FROM = 95       # a Gem is used up, so below 5 stars only where the guide itself asks for one


def boosts(side, kind, level, dice=False):
    """What makes one attack hit harder, best first: (item, how much). Each attacks about once, so a Gem is as good as a Choice item.

    `dice`: the move hits 2 to 5 times. Loaded Dice makes that 4 or 5, which is half as much again."""
    return [*[("Loaded Dice", 1.5)] * dice, ("Choice Band" if side == "atk" else "Choice Specs", 1.5), *[(kind + " Gem", 1.5)] * (level >= GEMS_FROM), ("Life Orb", 1.3), *((i, 1.2) for i in PLATES[kind]), ("Expert Belt", 1.2),
            ("Muscle Band" if side == "atk" else "Wise Glasses", 1.1)]


def rolls(p, move):
    """Whether Loaded Dice helps: not with Skill Link, which already hits 5 times."""
    return move in SEVERAL and bool(p) and p.get("ability") != "Skill Link"


def used_move(b, c, p):
    """The move a place in the team is there for."""
    return c and c.get("move") or next((m for o in b.get("moves", ()) for m in o if p and m in p["moves"]), None) or b.get("moves", [[None]])[0][0]


def options(ref, b, c, p, level):
    """Every item worth browsing for one of the six, best first. The page says what each does and who already holds it."""
    move, asked = used_move(b, c, p), [b[k] for k in ("item", "or_item") if b.get(k)]
    if not move or "job" in b and not c or move in SWAPS:
        found = []
    elif move in STEALS:
        return ["No item"]
    elif move in HITS and ("job" not in b or "attack" in b):
        side = HITS[move][2]
        found = [i for i, _ in boosts(side, c["hit"][1] if c and c.get("hit") else kind(ref, move), level, rolls(p, move))] + ["Choice Scarf", "Focus Sash"]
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
        if "attack" in b and move in HITS and asked in ("Choice Band", "Choice Specs"):          # the one for the side this attack uses
            asked = "Choice Specs" if HITS[move][2] == "spa" else "Choice Band"
        if c and asked == "Loaded Dice" and not rolls(p, move):          # it does nothing for a move that hits once
            asked = None
        if "job" in b and not c or not asked and (not c or move in SWAPS or not event and move not in HITS):
            continue
        if not asked and move in STEALS:
            asked = "No item"                 # it has to have its hands free
        free = next((i for i in (asked, b.get("or_item")) if i and i not in used), None)
        if free:
            give(n, free)
        elif c and move in HITS and ("job" not in b or "attack" in b):
            hits.append((n, damage(ref, p, move, level, 252) * (.01 if b.get("spare") else 1), boosts(HITS[move][2], c["hit"][1] if c.get("hit") else kind(ref, move), level, rolls(p, move)), asked))
        else:
            rest.append((n, ["Light Clay"] * (move in SCREENS) + HELPERS, asked))
    for _, _, n, item, asked in sorted((-power * (more - 1), k, n, item, asked) for n, power, wish, asked in hits for k, (item, more) in enumerate(wish)):
        if out[n][0] is None and item not in used:
            give(n, item, asked)
    for n, wish, asked in rest:
        give(n, next((i for i in wish if i not in used), None), asked)
    return out


def said(cell, slot, b, p):
    """What a turn says once build `b` has the place: the guide's words, or its own move if the guide means another Pokemon's."""
    if not any(m in cell for x in slot for c in x["moves"] for m in c):
        return cell                     # "(faints)" and the like
    for choice in b["moves"]:
        if cell in choice:
            return cell if not p or cell in p["moves"] else next((m for m in choice if m in p["moves"]), cell)
    if any(m in cell for m in [m for c in b["moves"] for m in c] + b.get("nice", [])):
        return cell
    return next((m for m in b["moves"][0] if p and m in p["moves"]), b["moves"][0][0])


def turns(r, n, way, mons):
    """Position n's turns with the Pokemon really in the team: [(what it does, its name)]. No name where the guide leaves open whose turn it is."""
    out = []
    for i, row in enumerate(r["turns"]):
        k = r["spots"][i][n] if "spots" in r else i
        if k is None:
            out.append((row[n], None))
            continue
        slot, c = r["positions"][n][k], way[k]
        b = slot[c["build"] if c else 0]
        if "job" in b:
            out.append((c["move"], mons[c["id"]]["species"]) if c else (row[n], None))
        else:
            out.append((said(row[n], slot, b, c and mons[c["id"]]), b["species"]))
    return out


def to_beat(r, turn):
    """The Speed it takes to move before an event raid's boss. Tailwind doubles yours, and lasts 4 turns with the one it's used in."""
    speeds = r.get("speed", TYPICAL)
    now = speeds[turn] if isinstance(speeds, list) else speeds
    return now / 2 if any("Tailwind" in cell for row in r["turns"][max(0, turn - 3):turn + 1] for cell in row[:4]) else now


def race(ref, r, turn, p, c, level, scarf=False):
    """Its Speed on this turn and the boss's, where the guide gives one: [its own, with Tailwind or None, the boss's, whether that counts a Choice Scarf]"""
    if "speed" not in r or not c.get("hit"):
        return None
    boss = r["speed"][turn] if isinstance(r["speed"], list) else r["speed"]
    mine = speed(ref, p, max([inside(p, level)] + [t[1] for t in c["todo"] if t[0] == "level"]))
    if scarf:
        mine = mine * 3 // 2
    return [mine, mine * 2 if to_beat(r, turn) < boss and turn + 1 not in r.get("late", ()) else None, boss, scarf]          # "late": turns where the Tailwind comes after the boss


def training(ref, r, level, top, teams, slots, by_id):
    """What to level and EV train before an event raid, from what the player already owns.

    "team": those in the plan that aren't finished. "spare": others that meet the player's rule, see worth_training(),
    already know a good move for it and only lack levels or EVs. "legends": what would make the legendaries that fit better."""
    def needs(p, c, turn):
        out, evs = [], list(p.get("evs") or [0] * 6)
        if (p.get("level") or 0) < level:
            out.append(["level", p.get("level"), top, level])
        if not c.get("hit"):
            return out + [["teach", t[1]] for t in c["todo"] if t[0] == "teach"]
        side = STATS.index(c["hit"][0])
        if evs[side] < TRAINED:
            out.append(["ev", STATS[side], evs[side], all(t[0] != "train" for t in c["todo"])])          # True: it helps, but the plan works without
        grown = dict(p, evs=evs[:5] + [252])
        beat = to_beat(r, turn)
        if speed(ref, p, top) <= beat < speed(ref, grown, top) and sum(evs) - evs[5] - evs[side] <= 6:          # no room for Speed without undoing others
            out.append(["ev", "spe", evs[5], False])
        return out + [["teach", t[1]] for t in c["todo"] if t[0] == "teach"]

    team, spare, legends, used = [], {}, {}, {place["use"] for t in teams for place in t["places"]}
    for n, t in enumerate(teams):
        for k, place in enumerate(t["places"]):
            c = next((c for c in slots[n][k] if c["id"] == place["use"]), None)
            todo = needs(by_id[c["id"]], c, k) if c else []
            if todo:
                team.append({"id": c["id"], "position": n, "turn": k, "todo": todo, "physical": bool(c.get("hit")) and c["hit"][0] == "atk", "fits": not c.get("hit") or worth_training(by_id[c["id"]], c["hit"][0])})
            for c in slots[n][k]:
                p = by_id[c["id"]]
                kind = c.get("hit") and (p["species"] in LEGENDS or worth_training(p, c["hit"][0])) and c["hit"][0]
                if kind and p["species"] in LEGENDS:
                    base = ref.species[p["species"]]["stats"]
                    if base[STATS.index(kind)] < max(base[1], base[3]):          # not worth changing it for its weaker attack
                        continue
                    i, good = STATS.index(kind), NATURES.get(p["nature"], (None, None))
                    change = [["nature", p["nature"], ["Modest", "Mild", "Rash"] if kind == "spa" else ["Adamant", "Lonely", "Naughty"]]] if good[0] != kind or good[1] == "spe" else []
                    change += [["iv", s, p["ivs"][STATS.index(s)], LEGENDS[p["species"]]] for s in (kind, "spe") if (p["ivs"][STATS.index(s)] or 0) < FINE]
                    change += [["ev", s, (p.get("evs") or [0] * 6)[STATS.index(s)], False] for s in (kind, "spe") if (p.get("evs") or [0] * 6)[STATS.index(s)] < 248]
                    if change:
                        legends[c["id"]] = {"id": c["id"], "physical": kind == "atk", "todo": change, "used": c["id"] in used}
                    continue
                if c["id"] in used or not kind or p.get("stock") or any(x[0] == "teach" for x in c["todo"]):
                    continue
                todo = [x for x in needs(p, c, 0) if x[0] == "level" or not x[3]]
                if (p.get("level") or 0) < level or any(x[1] == kind for x in todo):
                    x = spare.setdefault(c["id"], {"id": c["id"], "move": c["move"], "physical": kind == "atk", "todo": todo, "turns": [], "evolves": any(s["from"] == ref.species[p["species"]]["id"] for s in ref.species.values())})
                    x["turns"] = sorted({*x["turns"], k})
    return {"team": team, "legends": sorted(legends.values(), key=lambda x: (not x["used"], x["id"])), "spare": sorted(spare.values(), key=lambda x: -(by_id[x["id"]].get("level") or 0))}


def board(ref, guides, mons, people=(), picks=None, who=None, jobs=None):
    """Every raid with the player's own Pokemon filled in.

    `people` are the characters. With four or more, each position gets its own; `who` asks about one character in every position.
    `picks`: {"raid|strategy|position|place": id}, the player's own choices. With "who" as the place, it's the character that won there.
    A choice never moves the characters around, and one that would break the own-OT rule is left out and named in "aside".
    `jobs`: who fits what, kept between calls for as long as `mons` stays the same."""
    picks, out, jobs = picks or {}, [], {} if jobs is None else jobs
    by_id = {p["id"]: p for p in mons}
    people = [a for a in people if a["id"] == who] if who else [a for a in people if a["ot"]]
    together = not who and len({a.get("login", a["id"]) for a in people}) > 3
    for r in guides:
        level, own = RULES[r["stars"]]
        level = r.get("level", level)          # some guides count on level 100 stats, though the raid lets lower ones in
        own, pick = r.get("own", own), quick if r.get("event") else team
        teams, filled, start = [], [], "%s|%s|" % (r["name"], r["strategy"])
        said_so = {tuple(k[len(start):].split("|")): v for k, v in picks.items() if k.startswith(start)}
        seats = {int(n): v for (n, k), v in said_so.items() if k == "who"}
        mine = [{int(k): v for (m, k), v in said_so.items() if k != "who" and int(m) == n} for n in range(len(r["positions"]))]
        for n, position in enumerate(r["positions"]):
            slots, chosen = [], {}
            for k, slot in enumerate(position):
                if "job" in slot[0]:
                    job = {x: v for x, v in slot[0].items() if x not in ("note", "item", "outspeed", "spare")}
                    if "attack" in job:
                        job["beat"], job["takes"] = to_beat(r, k), takes(ref, r, k, job["attack"])
                        job["scarf"] = slot[0].get("item") == "Choice Scarf"
                        job["helped"] = helps(r["turns"], k) + ["Snow"] * (k + 1 in r.get("snow", ()))
                    what = json.dumps([level, job])
                    if what not in jobs:
                        jobs[what] = suits(ref, mons, job, level)
                    found = jobs[what]
                else:
                    what = json.dumps([level, slot])
                    if what not in jobs:
                        jobs[what] = candidates(ref, mons, slot, level)
                    found = jobs[what]
                chosen.update({k: accept(c) for c in found if c["id"] == mine[n].get(k)})
                slots.append(found)
            filled.append((slots, chosen))
        free, kept = [slots for slots, _ in filled], [{}] * len(filled)
        if together:
            how = (1, r.get("home", 8)) if r.get("event") else (3, 20)
            plain = best = four(free, people, own, pick, *how, seats=seats)
            asked = [dict(chosen) for _, chosen in filled]
            while any(asked):
                taken = [{c["id"] for m, chosen in enumerate(asked) if m != n for c in chosen.values()} for n in range(4)]
                left = [[[c for c in found if c["id"] not in taken[n]] for found in slots] for n, slots in enumerate(free)]
                kept = [keep_legal(left[n], chosen, plain[n][1], own, pick) for n, chosen in enumerate(asked)]
                best = four([[[kept[n][k]] if k in kept[n] else found for k, found in enumerate(slots)] for n, slots in enumerate(left)], people, own, pick, *how,
                            seats={n: a["id"] for n, (_, a) in enumerate(plain)})
                short = [n for n in range(4) if best[n][0][1] < min(own, plain[n][0][1])]
                if not short and kept == asked:
                    break
                if short:          # a choice for one position took a Pokemon that another needs for its own OT
                    took = [(m, k) for m in range(4) for k, c in kept[m].items() if m not in short and c["ot"] in {plain[n][1]["ot"] for n in short}]
                    m, k = (took or [(m, k) for m in range(4) for k in kept[m]])[0]
                    del kept[m][k]
                asked = kept          # what was left out is free for the other positions again
            else:
                best, kept = plain, [{}] * 4
        else:
            best = []
            for n, (slots, chosen) in enumerate(filled):
                ways = []
                for a in people or [None]:
                    keep = keep_legal(slots, chosen, a, own, pick)
                    ways.append((pick([[keep[k]] if k in keep else found for k, found in enumerate(slots)], a, own), a, keep))
                t, a, kept[n] = min(ways, key=lambda w: w[0][0])
                best.append((t, a))
        filled = [([[kept[n][k] if k in kept[n] and c["id"] == kept[n][k]["id"] else c for c in found] for k, found in enumerate(slots)], chosen) for n, (slots, chosen) in enumerate(filled)]
        for n, (position, (slots, _), ((_, have, way), me)) in enumerate(zip(r["positions"], filled, best)):
            places = []
            held = items(ref, position, way, by_id, level, r.get("event"))
            for k, (slot, found, use, (item, instead)) in enumerate(zip(position, slots, way, held)):
                show = found[:SHOWN]
                if me and me["ot"]:          # always offer some with the right OT
                    show += [c for c in found[SHOWN:] if c["ot"] == me["ot"]][:3]
                if use and all(c["id"] != use["id"] for c in show):
                    show = [use] + show
                places.append({"use": use and use["id"], "item": item, "instead": instead,
                               "options": options(ref, slot[use["build"] if use else 0], use, use and by_id[use["id"]], level), "more": len(found) - len(show), "ideas": ideas(ref, mons, slot, {c["id"] for c in found}),
                               "found": [dict({x: c[x] for x in ("id", "build", "status", "off", "todo", "move", "hit", "chance", "safer", "better") if x in c}, speed=race(ref, r, k, by_id[c["id"]], c, level, slot[c["build"]].get("item") == "Choice Scarf")) for c in show]})
            used = [c and c["id"] for c in way]
            teams.append({"who": me and me["id"], "chosen": [k for k in mine[n] if used[k] == mine[n][k]], "aside": [i for k, i in mine[n].items() if used[k] != i and i in by_id], "own": have, "places": places, "turns": turns(r, n, way, by_id)})
        out.append(dict(r, level=level, top=TOP.get(level), own=own, teams=teams, together=together,
                        train=training(ref, r, level, TOP.get(level, level), teams, [slots for slots, _ in filled], by_id) if r.get("event") and together else None))
    return out
