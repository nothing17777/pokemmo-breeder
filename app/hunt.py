"""Breeding normal Pokemon over and over, hoping that one egg is shiny.

Every breed uses up both parents and gives one baby of the family being hunted.
That baby can be a parent in the next round, so what runs out is the partners:
Ditto, or males that share an egg group with a female of the family.
"""
import random

from .planner import gender_fee
from .reference import SIBLING_MOTHER, gift, trained


def sort_out(ref, line, mons, own_ot):
    """-> (own family {F, M, N}, Ditto, males of other families, {why: how many are left out})"""
    family, dittos, males, left = {"F": [], "M": [], "N": []}, [], [], {}
    kinds = ref.breedable(line)
    if not kinds:
        raise ValueError("That Pokémon can't be bred.")
    groups, male = set(ref.groups(line)), ref.male(line)
    for p in mons:
        s = ref.species[p["species"]]
        ours = ref.line(s["name"]) == line
        ditto = s["name"] == "Ditto"
        if not (ours or ditto or male is not None and male < 1 and p["gender"] == "M" and s["male"] is not None and groups & set(s["groups"])):
            continue
        why = ("shiny" if p["shiny"] else "marked keep" if p["keep"] else "starters or gifts" if gift(p) else "raid Pokémon" if p.get("raid") else
               "EV trained" if trained(p) and not p.get("stock") else "Alphas" if p["alpha"] else "with a costume" if p.get("costume") else "babies that have to evolve first" if s["baby"] else "can't breed" if not s["breeds"] else None)
        if why:
            left[why] = left.get(why, 0) + 1
        elif ditto:
            dittos.append(p)
        elif ours:
            family["N" if male is None else p["gender"]].append(p)
        else:
            males.append(p)
    # Spend the ones worth least first.
    worth = lambda p: (sum(v == 31 for v in p["ivs"]), sum(v or 0 for v in p["ivs"]), bool(p["hidden"]), p["id"])
    mine = lambda p: bool(p.get("ot")) and p["ot"] == own_ot.get(p["account_id"])
    for l in family.values():             # a parent of the family with your OT keeps it on the baby
        l.sort(key=lambda p: (not mine(p), worth(p)))
    for l in (dittos, males):
        l.sort(key=worth)
    return family, dittos, males, left


def first_round(ref, line, family, dittos, males):
    """As many pairs as fit at once, breeding the family with itself only when that makes more. -> [(main, partner)]"""
    f, m, n, d, guys = (list(l) for l in (family["F"], family["M"], family["N"], dittos, males))
    total = lambda y: y + min(len(f) - y, len(guys)) + min(max(0, len(f) - y - len(guys)) + len(m) - y, len(d))
    inside = max(range(min(len(f), len(m)) + 1), key=lambda y: (total(y), -y))
    out = [(f.pop(0), m.pop(0)) for _ in range(inside)]
    out += [(f.pop(0), guys.pop(0)) for _ in range(min(len(f), len(guys)))]
    rest = f + m + n
    out += [(rest.pop(0), d.pop(0)) for _ in range(min(len(rest), len(d)))]
    while n and len(rest) > 1:             # genderless ones also breed with each other
        out.append((rest.pop(0), rest.pop(0)))
    return out


def about(family, dittos, guys, female, runs=200):
    """Eggs to expect when genders are left to chance, by playing it out. Outside males go to females, Dittos to the rest."""
    rnd, total = random.Random(1), 0
    for _ in range(runs):
        f, m, n, d, g = (len(family["F"]), len(family["M"]), len(family["N"]), dittos, guys)
        while True:
            if f and g:
                f, g = f - 1, g - 1
            elif m and d:
                m, d = m - 1, d - 1
            elif n and d:
                n, d = n - 1, d - 1
            elif f and d:
                f, d = f - 1, d - 1
            elif f and m:
                f, m = f - 1, m - 1
            elif n > 1:
                n -= 2
            else:
                break
            total += 1
            if female is None:
                n += 1
            elif rnd.random() < female:
                f += 1
            else:
                m += 1
    return round(total / runs)


def hunt(ref, species, mons, own_ot=()):
    """-> {first: pairs to breed now, eggs: about how many in all when every baby goes back in, most: if every gender is chosen, ...}"""
    line = ref.line(species)
    family, dittos, males, left = sort_out(ref, line, mons, dict(own_ot))
    now, share, base = first_round(ref, line, family, dittos, males), ref.male(line), ref.by_id[line]
    twin = next((ref.by_id[v if line == k else k]["name"] for k, v in SIBLING_MOTHER.items() if line in (k, v)), None)
    if twin:         # Nidoran and the like: either can hatch, and either can be a parent of the next
        share = 0.5
    own = sum(map(len, family.values()))
    reuse = "evolve" if not base["breeds"] else None       # why a baby can't go straight back in
    if reuse or not now:
        eggs = most = len(now)
    else:
        # A partner is used up and the baby takes its parent's place. Two of the family give one back, so that works for all but the last.
        plain = len(dittos) + (own - 1 if share is None or 0 < share < 1 else 0)
        guys = 0 if share is None or share == 1 else len(males)
        most, eggs = plain + guys, max(len(now), about(family, len(dittos), guys, None if share is None else 1 - share))
    return {"baby": base["name"], "eggs": eggs, "most": most, "first": [[a["id"], b["id"]] for a, b in now], "why_not": reuse, "twin": twin, "left": left,
            "groups": sorted(ref.groups(line)) if share is not None and share < 1 else [], "gender_fee": max(gender_fee(share, "F"), gender_fee(share, "M")), "male": share,
            "family": own, "females": len(family["F"]), "ditto": len(dittos), "males": len(males)}
