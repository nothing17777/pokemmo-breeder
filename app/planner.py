"""Works out breeding plans from the Pokemon you own.

What the game guarantees (from the text of its own breeding screen):
  * three IVs are passed down unchanged and the other three are averaged, so a
    stat never lands below the lower parent. If both parents meet a minimum,
    the child does too.
  * a Power item guarantees the holder's IV in one stat.
  * an Everstone guarantees the holder's nature.
  * an egg move known by EITHER parent is inherited.
  * a child inherits the hidden ability of any parent from its own family
    (developers' changelog, 24 June 2022). A Ditto's doesn't count.
  * Nidoran and Volbeat/Illumise: the gender chosen for the egg decides the
    species (changelog, 17 March 2020), whichever of the two the parent is.
  * an event costume passes down from the parent of the baby's own family,
    father or mother. Two parents with costumes can't breed, and neither can
    one whose baby would be another family (Game Master Enzo on the forum,
    2 July 2026). So a costume is never multiplied, only kept.
  * both parents are used up, and each holds one item.

A wanted Pokemon is a "need": a set of stats, plus nature, moves and hidden
ability. A cost table is filled in from the smallest needs up. Every need can
be met by something owned, by breeding two smaller needs, or by buying. Buying
is priced far above everything else, so a plan with no purchases wins whenever
one is found. The table ignores that a Pokemon can only be used once, so the
plan is read back with a `used` set (never reuses one), and Pokemon wanted
twice are made dearer before trying again.

The search can therefore miss a clever plan, but never returns an illegal one.
"""
import math
import random
import time
from itertools import combinations, product

from .reference import GROW, POWER, SIBLING_MOTHER, STATS, gift

INF = float("inf")
BUY = 1_000_000          # an outside Pokemon with one wanted trait
BUY_PLAIN = 300_000      # an outside Pokemon wanted only for its species
STEP = 1_000
DEFAULTS = {"power_item": 10_000, "everstone": 5_000, "parent": 10_000}    # items are used up; an Everstone and a bought parent are rough market prices


class PlanError(ValueError):
    pass


SIBLINGS, SIBLING_FEE = {*SIBLING_MOTHER, *SIBLING_MOTHER.values()}, 5_000


def gender_fee(male, gender):
    """What the daycare charges to choose a gender (rarer costs more)."""
    if male is None or male in (0.0, 1.0):
        return 0
    share = male if gender == "M" else 1 - male
    return 5_000 if share >= 0.5 else 10_000 if share >= 0.25 else 25_000


class Kind:
    """Lines that are interchangeable for this plan, e.g. every Dragon-only line."""
    def __init__(self, groups, male, carry, natural, label, buy=False, lines=()):
        self.groups, self.male, self.carry, self.natural = groups, male, carry, natural
        self.label, self.buy, self.lines = label, buy, set(lines)
        self.owned = {"F": [], "M": [], "N": []}
        self.source = False
        self.mother = None       # the sister family, whose mothers can hatch this one too

    def fee(self, gender):
        """What choosing the baby's gender costs. For Nidoran and the like it always has to be chosen: it decides the species."""
        return SIBLING_FEE if self.lines & SIBLINGS else 0 if gender in "AN" else gender_fee(self.male, gender)

    @property
    def genders(self):
        if self.male is None:
            return ("N",)
        return ("F",) if self.male == 0 else ("M",) if self.male == 1 else ("F", "M")


class Planner:
    def __init__(self, ref, pokemon, prices=None, home=None):
        self.ref = ref
        self.prices = dict(DEFAULTS, **(prices or {}))
        self.home = home
        self.skipped, self.costumed = {}, []
        self.pokemon = self.plain = [p for p in pokemon if self._usable(p)]

    def _usable(self, p):
        why = None
        s = self.ref.species.get(p["species"])
        if s is None:
            why = "unknown species"
        elif p.get("keep"):
            why = "marked keep"
        elif gift(p):
            why = "starter or gift"
        elif p.get("shiny"):
            why = "shiny"          # shinies only breed with shinies
        elif not s["breeds"] and not (s["baby"] and self.ref.breedable(self.ref.line(s["name"]))):
            why = "can't breed"
        elif s["name"] != "Ditto" and s["male"] is not None and p.get("gender") not in ("M", "F"):
            why = "gender missing"
        elif p.get("costume"):
            why = "with a costume"       # only used when the plan is to keep the costume
            self.costumed.append(p)
        if why:
            self.skipped[why] = self.skipped.get(why, 0) + 1
        return why is None

    # ---------------------------------------------------------------- set-up

    def _prepare(self, line, mins, nature, moves, hidden, allow_buy, costume=False):
        ref = self.ref
        self.stats = [s for s in STATS if s in mins]
        self.mins, self.nature, self.moves, self.allow_buy = mins, nature, moves, allow_buy
        # Only one parent ever carries the nature down, so any of several will do.
        self.natures = (nature,) if isinstance(nature, str) else tuple(nature or ())
        self.k, self.m = len(self.stats), len(moves)
        self.nat_bit = 1 << self.k
        self.mv_shift = self.k + 1
        self.mv_mask = ((1 << self.m) - 1) << self.mv_shift
        self.ha_bit = 1 << (self.k + 1 + self.m)
        self.cos_bit = self.ha_bit << bool(hidden)
        self.size = self.cos_bit << bool(costume)
        self.hidden, self.costume = hidden, costume
        self.family = (self.ha_bit if hidden else 0) | (self.cos_bit if costume else 0)       # passed down by the family itself only
        self.kinds, self.kind_of = [], {}

        def bits(known):
            return sum(1 << (self.mv_shift + i) for i, mv in enumerate(moves) if mv in known)

        def add(ln, buy=False, alone=False):
            if ln in self.kind_of:
                self.kind_of[ln].buy |= buy
                return self.kind_of[ln]
            natural = bits(ref.natural(ln)) if moves else 0
            carry = (bits(ref.egg_moves(ln)) if moves else 0) | natural
            sig = (ref.groups(ln), ref.male(ln), carry, natural, buy)
            if not alone:
                for kd in self.kinds:
                    if kd.lines and not kd.source and getattr(kd, "sig", None) == sig:
                        kd.lines.add(ln)
                        self.kind_of[ln] = kd
                        return kd
            kd = Kind(sig[0], sig[1], carry, natural, ref.by_id[ln]["name"], buy, [ln])
            kd.sig = None if alone else sig
            self.kinds.append(kd)
            self.kind_of[ln] = kd
            return kd

        owned_lines = {ref.line(p["species"]) for p in self.pokemon if p["species"] != "Ditto"}
        if line is not None:
            self.target = add(line, buy=allow_buy, alone=True)
            if line in SIBLING_MOTHER and SIBLING_MOTHER[line] in owned_lines:
                self.target.mother = add(SIBLING_MOTHER[line], alone=True)
        else:
            self.target = None

        if line is None:
            for ln in owned_lines:
                add(ln, alone=True)
        elif self.target.male is not None:
            near = set(self.target.groups)
            relays = []
            if moves:            # unowned lines that can hatch with a wanted move
                for ln in ref.lines:
                    if (ref.breedable(ln) and ref.male(ln) not in (None, 0.0, 1.0) and ln != line
                            and ref.groups(ln) & near and ref.egg_moves(ln) & set(moves)):
                        relays.append(ln)
            wide = set(near)
            for ln in relays:
                wide |= ref.groups(ln)
            while True:          # follow owned Pokemon from egg group to egg group
                more = {g for ln in owned_lines if ref.male(ln) is not None and ref.groups(ln) & wide
                        for g in ref.groups(ln)}
                if more <= wide:
                    break
                wide |= more
            for ln in owned_lines:
                if ref.groups(ln) & wide and ref.male(ln) is not None:
                    add(ln, alone=ln in SIBLINGS)
            if allow_buy:
                for ln in relays:
                    add(ln, buy=True)
                for g in sorted(near):
                    self.kinds.append(Kind(frozenset([g]), 0.5, 0, 0, "any %s-group Pokémon" % g, True))
                for g in sorted(wide):
                    for i, mv in enumerate(moves):
                        names = [s["name"] for s in ref.species.values()
                                 if s["breeds"] and g in s["groups"] and s["male"] not in (None, 0.0)
                                 and mv in ref.taught(s)]
                        if names:
                            bit = 1 << (self.mv_shift + i)
                            kd = Kind(frozenset([g]), 1.0, bit, bit, "", True)
                            kd.source, kd.names, kd.move = True, names, mv
                            self.kinds.append(kd)

        self.ditto = []
        self.has = {}
        for p in self.pokemon:
            got = 0
            for i, st in enumerate(self.stats):
                v = (p["ivs"] or [None] * 6)[STATS.index(st)]
                if v is not None and v >= mins[st]:
                    got |= 1 << i
            if nature and p.get("nature") in self.natures:
                got |= self.nat_bit
            if p["species"] == "Ditto":
                self.has[p["id"]] = got
                self.ditto.append(p)
                continue
            kd = self.kind_of.get(ref.line(p["species"]))
            if not kd:
                continue
            got |= bits(p.get("moves") or []) | kd.natural
            if hidden and p.get("hidden") and kd is self.target:
                got |= self.ha_bit
            if costume and p.get("costume"):
                got |= self.cos_bit
            self.has[p["id"]] = got
            kd.owned["N" if kd.male is None else p["gender"]].append(p)

        self._path = set()       # what is being bred right now, outermost first
        self._dead = set()       # what turned out to be impossible with the Pokemon left
        self.surcharge = {}
        self.worth = {}
        for p in self.pokemon:
            ivs = [v for v in (p["ivs"] or []) if v is not None]
            w = 300 + 1500 * sum(v >= 31 for v in ivs) + 10 * sum(ivs) // 6
            w += 40 * (p.get("level") or 1)       # don't spend a trained Pokemon as filler
            w += 4000 * bool(p.get("alpha")) + 1500 * bool(p.get("hidden"))
            w += 250 * bool(self.home and p.get("account_id") != self.home)
            self.worth[p["id"]] = w
        self.order = sorted(range(self.size), key=lambda s: bin(s).count("1"))
        self.splits = [self._split(s) for s in range(self.size)]

    def _split(self, need):
        """Every way to breed `need`: (main need, partner need, main item, partner item, cost)."""
        G = need & (self.nat_bit - 1)
        bits = [1 << i for i in range(self.k) if G >> i & 1]
        ha = need & self.ha_bit if self.hidden else 0
        cos = need & self.cos_bit if self.costume else 0       # exactly one parent wears it
        P, E = self.prices["power_item"], self.prices["everstone"]
        base = []
        if need & self.nat_bit:
            N = self.nat_bit
            if not bits:
                base = [(N, 0, "E", None, E), (0, N, None, "E", E)]
            for a in bits:
                base += [(G ^ a | N, G, "E", a, P + E), (G, G ^ a | N, a, "E", P + E)]
        elif not bits:
            base = [(0, 0, None, None, 0)]
        elif len(bits) == 1:
            base = [(G, 0, G, None, P), (0, G, None, G, P)]
        else:
            base = [(G ^ b, G ^ a, a, b, 2 * P) for a in bits for b in bits if a != b]
        mv = need & self.mv_mask
        singles = [1 << i for i in range(self.mv_shift, self.mv_shift + self.m) if mv >> i & 1]
        parts = {0, mv} | set(singles) | {mv ^ s for s in singles}
        return [(m | part | (0 if other else ha) | (0 if worn else cos), p | (mv ^ part) | (ha if other else 0) | (cos if worn else 0), im, ip, c + STEP)
                for (m, p, im, ip, c), part in product(base, parts) for other in ((False, True) if ha else (False,)) for worn in ((False, True) if cos else (False,))]

    # ------------------------------------------------------------ cost table

    def _buy(self, kd, need):
        if not kd.buy:
            return INF
        n = bin(need).count("1")
        if kd.source:
            return BUY if need == 0 else INF      # its move is built in
        if n > 1 and kd is self.target and kd.male == 1 \
                and not need & (2 * self.nat_bit - 1):
            return BUY * n     # only breeds with Ditto, so moves can't be combined by breeding
        return BUY_PLAIN if n == 0 else BUY if n == 1 else INF

    def _buy_ditto(self, need):
        if not self.allow_buy or need & ~(2 * self.nat_bit - 1):
            return INF
        n = bin(need).count("1")
        if n > 1:            # male-only lines have no other partner to combine traits with
            only_ditto = self.target and self.target.male == 1
            return BUY * 1.2 * n * n if only_ditto else INF
        return BUY_PLAIN * 1.5 if n == 0 else BUY * 1.2

    def _candidates(self, mons):
        """need -> owned Pokemon that meet it, cheapest first."""
        ranked = sorted(mons, key=lambda p: self.worth[p["id"]] + self.surcharge.get(p["id"], 0))
        table = [[] for _ in range(self.size)]
        for p in ranked:
            has, sub = self.has[p["id"]], 0
            sub = has = has & (self.size - 1)
            while True:
                if not self.costume or not has & self.cos_bit or sub & self.cos_bit:        # never as the parent without a costume
                    table[sub].append(p)
                if not sub:
                    break
                sub = (sub - 1) & has
        return table

    def _price(self, p):
        return self.worth[p["id"]] + self.surcharge.get(p["id"], 0)

    def _fill(self):
        size = self.size
        self.dcand = self._candidates(self.ditto)
        self.D = [min(self._price(c[0]) if c else INF, self._buy_ditto(s)) for s, c in enumerate(self.dcand)]
        groups = {g for kd in self.kinds for g in kd.groups}
        self.GM = {g: [INF] * size for g in groups}
        for kd in self.kinds:
            kd.cand = {g: self._candidates(kd.owned[g]) for g in kd.genders}
            kd.cost = {g: [INF] * size for g in kd.genders + ("A",)}
            kd.breed = [INF] * size
        for s in self.order:
            # Needs this small can be handed between lines unchanged, so repeat until settled.
            relax = bin(s & (self.nat_bit - 1)).count("1") <= (0 if s & self.nat_bit else 1)
            for _ in range(5 if relax else 1):
                changed = False
                for kd in self.kinds:
                    changed |= self._fill_one(kd, s)
                if not changed:
                    break

    def _fill_one(self, kd, s):
        if s & self.family and kd is not self.target:
            return False
        eff = s & ~kd.natural
        if eff != s:
            for g in kd.cost:
                kd.cost[g][s] = kd.cost[g][eff]
            b = INF
        else:
            b = self._breed_cost(kd, s)
        if eff == s:
            kd.breed[s] = b
            buy = self._buy(kd, s)
            best = INF
            for g in kd.genders:
                c = kd.cand[g][s]
                own = self._price(c[0]) if c else INF
                kd.cost[g][s] = min(own, buy, b + kd.fee(g))
                best = min(best, own, buy)
            kd.cost["A"][s] = min(best, b + kd.fee("A"))
        changed = False
        if "M" in kd.cost:
            v = kd.cost["M"][s]
            for g in kd.groups:
                if v < self.GM[g][s]:
                    self.GM[g][s] = v
                    changed = True
        return changed

    def _breed_cost(self, kd, s):
        if kd.source or (s & self.mv_mask) & ~kd.carry:
            return INF
        best = INF
        D, A = self.D, kd.cost["A"]
        for main, partner, _, _, c in self.splits[s]:
            v = A[main] + D[partner] + c
            if v < best:
                best = v
        if kd.male is None:
            N = kd.cost["N"]
            for main, partner, _, _, c in self.splits[s]:
                v = N[main] + N[partner] + c
                if v < best:
                    best = v
        mum = kd if "F" in kd.cost else kd.mother
        if mum:
            F = mum.cost["F"]
            for g in mum.groups:
                M = self.GM[g]
                for main, partner, _, _, c in self.splits[s]:
                    v = F[main] + M[partner] + c
                    if v < best:
                        best = v
        return best

    # ----------------------------------------------------------- read it back

    def _start(self, kd, g, need, used):
        self._path, self._dead = set(), set()
        return self._read(kd, g, need, used)

    def _own(self, cand, used):
        for p in cand:
            if p["id"] not in used:
                return p
        return None

    def _estimate(self, kd, g, s, used):
        """Cheapest way to get this need given what is already spoken for."""
        if s & self.family and kd is not self.target:
            return INF, None, None
        s &= ~kd.natural
        options = []
        for h in (kd.genders if g == "A" else (g,)):
            if h not in kd.cand:
                return INF, None, None
            p = self._own(kd.cand[h][s], used)
            if p:
                options.append((self._price(p), "own", p))
        if (id(kd), s) not in self._path and (id(kd), s) not in self._dead:
            options.append((kd.breed[s] + kd.fee(g), "breed", None))
        options.append((self._buy(kd, s), "buy", None))
        return min(options, key=lambda o: o[0])

    def _estimate_ditto(self, s, used):
        p = self._own(self.dcand[s], used)
        a = (self._price(p), "own", p) if p else (INF, None, None)
        return min(a, (self._buy_ditto(s), "buy", None), key=lambda o: o[0])

    def _read(self, kd, g, s, used):
        cost, how, p = self._estimate(kd, g, s, used)
        if cost == INF:
            return None
        s_eff = s & ~kd.natural
        teach = [mv for i, mv in enumerate(self.moves) if s & kd.natural & (1 << (self.mv_shift + i))]
        if how == "own":
            used.add(p["id"])
            known = set(p.get("moves") or [])
            return {"how": "own", "pokemon": p, "need": s, "kind": kd, "gender": p.get("gender") or "N",
                    "teach": [t for t in teach if t not in known]}
        if how == "breed":
            before, step = set(used), (id(kd), s_eff)
            self._path.add(step)      # a chain never needs to breed the same thing twice in a row
            tree = None
            while tree is None:
                ruled_out = len(self._dead)
                tree = self._read_breed(kd, g, s_eff, used, teach)
                if tree is None:
                    used.clear()
                    used.update(before)
                    if len(self._dead) == ruled_out:
                        break         # nothing new was learned, so no other route is left
            self._path.discard(step)
            if tree:
                return tree
            self._dead.add(step)
            if self._buy(kd, s_eff) == INF:
                return None
        return {"how": "buy", "need": s_eff, "kind": kd, "gender": g if g != "A" else
                (kd.genders[0] if len(kd.genders) == 1 else "A"), "teach": teach}

    def _read_breed(self, kd, g, s_eff, used, teach):
        best = None
        pairs = []
        if kd.male is None:
            pairs.append((kd, "N", [kd], "N"))
        mum = kd if "F" in kd.genders else kd.mother
        if mum:
            partners = [q for q in self.kinds if q.groups & mum.groups and "M" in q.genders]
            pairs.append((mum, "F", partners, "M"))
        memo = {}
        def est(k2, g2, s2):
            key = (id(k2), g2, s2)
            if key not in memo:
                memo[key] = self._estimate(k2, g2, s2, used)[0]
            return memo[key]
        for main, partner, im, ip, c in self.splits[s_eff]:
            v = est(kd, "A", main) + self._estimate_ditto(partner, used)[0] + c
            if v < INF and (best is None or v < best[0]):
                best = (v, kd, "A", None, None, main, partner, im, ip)
            for mk, mg, partners, pg in pairs:
                # The table ignores what's already used, so it can only be too low: safe to skip on.
                if best and mk.cost[mg][main] + c >= best[0]:
                    continue
                a = est(mk, mg, main) + c
                if a == INF or (best and a >= best[0]):
                    continue
                for q in partners:
                    if best and a + q.cost[pg][partner] >= best[0]:
                        continue
                    v = a + est(q, pg, partner)
                    if v < INF and (best is None or v < best[0]):
                        best = (v, mk, mg, q, pg, main, partner, im, ip)
        if best is None:
            return None
        _, mk, mg, q, pg, main, partner, im, ip = best

        def read_partner():
            if q is not None:
                return self._read(q, pg, partner, used)
            _, h, d = self._estimate_ditto(partner, used)
            if h == "own":
                used.add(d["id"])
                return {"how": "own", "pokemon": d, "need": partner, "kind": None, "gender": "N", "teach": []}
            return {"how": "buy", "need": partner, "kind": None, "gender": "N", "teach": []} if h else None

        # The harder half chooses first.
        if bin(partner).count("1") > bin(main).count("1"):
            second = read_partner()
            first = second and self._read(mk, mg, main, used)
        else:
            first = self._read(mk, mg, main, used)
            second = first and read_partner()
        if not first or not second:
            return None
        if g == "A" and kd.lines & SIBLINGS:
            g = kd.genders[0]
        return {"how": "breed", "need": s_eff, "kind": kd, "gender": g, "teach": teach,
                "main": first, "partner": second, "items": [im, ip],
                "fee": kd.fee(g)}

    def _score(self, tree):
        if tree["how"] == "own":
            return self.worth[tree["pokemon"]["id"]]
        if tree["how"] == "buy":
            return self._buy(tree["kind"], tree["need"]) if tree["kind"] else self._buy_ditto(tree["need"])
        cost = STEP + tree["fee"]
        cost += sum(self.prices["everstone"] if i == "E" else self.prices["power_item"] for i in tree["items"] if i)
        return cost + self._score(tree["main"]) + self._score(tree["partner"])

    class _Free(set):
        """A used-set that never fills up, to see which Pokemon are wanted twice."""
        def __init__(self):
            super().__init__()
            self.seen = []

        def add(self, x):
            self.seen.append(x)

    def _search(self, kd, gender, need, budget=4.0, seed=7):
        """The cheapest plan found, and `self.floor`: a cost no plan can go below.

        Every Pokemon carries a surcharge that rises while the ideal plan wants it more than
        once and falls again when it isn't wanted. The ideal plan's cost minus all surcharges
        is a true lower limit, so meeting it proves the plan is the cheapest there is.
        """
        best, start, rng = None, time.time(), random.Random(seed)
        self.floor, price, step, stale, idle, fought = 0, {}, 1.0, 0, 0, set()
        while idle < 120:            # nothing has improved for a long while
            idle += 1
            self.surcharge = price
            self._fill()
            low = kd.cost[gender][need] - sum(price.values())
            if low < INF and low > self.floor + 1:
                self.floor, stale, idle = low, 0, 0
            else:
                stale += 1
                if stale % 6 == 0:
                    step = max(step * .7, .05)
            free = self._Free()
            self._start(kd, gender, need, free)
            wants = {}
            for x in free.seen:
                wants[x] = wants.get(x, 0) + 1
            fought |= {x for x, n in wants.items() if n > 1}
            # Read it back for real, also with a little noise so a near miss gets another chance.
            stuck = best is None or best[0] >= BUY_PLAIN       # long chains can hit dead ends: shuffle harder
            for noise in (0, 6_000, 60_000) if stuck else (0, 1_500, 6_000):
                if noise:
                    self.surcharge = {p["id"]: price.get(p["id"], 0) + rng.random() ** 2 * (400_000 if noise > 6_000 and p["id"] in fought else noise)
                                      for p in self.pokemon}
                    self._fill()
                tree = self._start(kd, gender, need, set())
                if tree and (best is None or self._score(tree) < best[0]):
                    best, idle = (self._score(tree), tree), 0
                if best and best[0] <= self.floor + 1 or time.time() - start > budget:
                    break
            if best and best[0] <= self.floor + 1 or time.time() - start > budget:
                break
            over = sum((n - 1) ** 2 for n in wants.values() if n > 1) + sum(1 for x in price if x not in wants)
            if not over:
                if best and best[0] < BUY_PLAIN:
                    break
                continue
            goal = best[0] if best and best[0] < BUY_PLAIN else max(low * 1.3, low + 40_000)
            move = step * max(goal - low, 2_000) / over
            price = dict(price)
            for x in set(price) | set(wants):
                v = price.get(x, 0) + move * (wants.get(x, 0) - 1)
                if v > 0:
                    price[x] = v
                else:
                    price.pop(x, None)
        return best and best[1]

    # ---------------------------------------------------------------- public

    def plan(self, species, mins, nature=None, moves=(), ability=None, gender=None, budget=4.0, partial=True, costume=False):
        ref = self.ref
        t = ref.species.get(species)
        if not t:
            raise PlanError("Unknown Pokémon: %s" % species)
        if not mins and not nature and not moves and not ability and not costume:
            raise PlanError("Pick at least one thing to aim for: an IV, a nature, a move or an ability.")
        line = ref.line(species)
        if not ref.breedable(line) or species == "Ditto":
            raise PlanError("%s can't be bred." % species)
        if costume and not ref.costume(line):
            raise PlanError("%s has no costume in PokeMMO." % species)
        wearing = [p for p in self.costumed if costume and ref.line(p["species"]) == line]
        self.pokemon = self.plain + wearing
        skipped = dict(self.skipped, **{"with a costume": len(self.costumed) - len(wearing)})
        notes = []
        if costume:
            notes.append("The baby gets the costume from the parent that wears it. Two with costumes can't breed together, so every step has exactly one, and the number you own never grows.")
        later, breed = [], []
        natural, egg = ref.natural(line, upto=species), ref.egg_moves(line)
        for mv in dict.fromkeys(moves):
            if mv in natural:
                lv = t["level"].get(mv)
                later.append({"move": mv, "how": "level %d" % lv if lv and lv > 1 else
                              "TM/HM" if mv in t["tm"] else "move tutor" if mv in t["tutor"] else "when it evolves" if mv in t["grow"] else "move relearner or an earlier stage"})
            elif mv in egg:
                breed.append(mv)
            else:
                raise PlanError("%s only knows %s if it came from an event, so it can't be bred or taught." % (species, mv) if mv in t["special"] else
                                "%s can't learn %s in PokeMMO." % (species, mv))
        if ability and ability not in t["abilities"] and ability != t["hidden"]:
            raise PlanError("%s can't have the ability %s." % (species, ability))
        hidden = bool(ability) and ability == t["hidden"]
        if hidden:
            notes.append("The baby inherits the hidden ability from a parent of its own family, so every step keeps one. "
                         "If it hatches with a normal ability active, an Ability Pill switches it.")
        elif ability and len(t["abilities"]) > 1:
            notes.append("%s isn't guaranteed. If the baby has the other ability, an Ability Pill switches it." % ability)
        if t["male"] in (0.0, 1.0) and ref.male(line) not in (0.0, 1.0, None):
            gender = "M" if t["male"] == 1 else "F"
            notes.append("%s has to be %s, so the last baby must be too." % (species, "male" if gender == "M" else "female"))
        if t["incense"]:
            notes.append("For a %s, a parent must hold %s in the last breed. That takes an item slot this plan "
                         "doesn't account for." % (species, t["incense"]))
        base = ref.by_id[line]
        for s in ref.lines[line]:
            for m in (x for x in moves if s["incense"] and x in s["egg"] and x not in base["egg"] and x not in natural):
                notes.append("%s is an egg move of %s, not of %s. A parent probably has to hold %s in each breed that passes it, "
                             "which this plan doesn't account for." % (m, s["name"], base["name"], s["incense"]))
        for m in breed:
            if any(m in s["egg_item"] for s in ref.lines[line]):
                notes.append("%s only passes on while a parent holds an item (a Light Ball in the original games), which this plan doesn't account for." % m)
        if line in SIBLINGS:
            both = [ref.by_id[k]["name"] for pair in SIBLING_MOTHER.items() if line in pair for k in pair]
            notes.append("%s and %s hatch from the same parents, and the gender decides which. Always choose %s at the daycare."
                         % (*both, "male" if base["male"] == 1 else "female"))
        genders = Kind(None, base["male"], 0, 0, "").genders
        want = gender if gender in genders else "A"

        def run(allow_buy):
            self._prepare(line, mins, nature, breed, hidden, allow_buy, costume)
            return self.size - 1 if nature else (self.size - 1) & ~self.nat_bit

        need = run(True)
        tree = self._search(self.target, want, need, budget)
        if not tree:
            raise PlanError("No breeding route found for that combination.")
        out = self.describe(tree, species)
        # How far above the lowest possible cost this could be, in percent. Rounded up, never down.
        gap = None if out["buys"] or not out["breeds"] else math.ceil(100 * max(0, self._score(tree) - self.floor - 1) / self._score(tree))
        out.update(later=later, notes=notes, partial=None, gap=gap)
        if out["buys"] and partial:
            out["partial"] = self._best_owned(run, want, species)
        out["skipped"] = {k: n for k, n in skipped.items() if n}
        return out

    def _best_owned(self, run, want, species):
        full = run(False)
        self._fill()
        subs, s = [], full
        while s:
            if not self.costume or s & self.cos_bit and s != self.cos_bit:
                subs.append(s)
            s = (s - 1) & full
        weight = lambda x: bin(x).count("1") + 0.5 * bool(x & self.nat_bit) + 0.5 * bool(x & (self.mv_mask | self.family))
        subs.sort(key=lambda x: (-weight(x), self.target.cost[want][x]))
        start = time.time()
        for s in subs:
            if self.target.cost[want][s] == INF:
                continue
            tree = self._start(self.target, want, s, set())
            if tree:
                return self.describe(tree, species)
            if time.time() - start > 3:
                break
        return None

    def sweep(self, minimum=31, most=10, budget=5.0, seed=7, want=STATS, must=(), natures=None, costume=False):
        """For each owned line, the best spread within `most` breeds and no purchases, as cheaply as can be found.

        One pass can miss a plan when two steps want the same Pokemon. So it's repeated with
        the contested ones priced higher, keeping each line's best, until time runs out.
        Only `want` stats count, `must` ones are always included, and so is one of `natures`.
        With `costume` it's each family you own a costume of, and every baby keeps it.
        """
        mins = {s: minimum for s in want}
        if not costume:
            self._prepare(None, mins, natures, [], False, False)
            rows = self._sweep(most, budget, seed, must, natures)
        else:
            rows, lines = [], sorted({self.ref.line(p["species"]) for p in self.costumed})
            for line in lines:           # one at a time, because a costume only stays within its own family
                self.pokemon = self.plain + [p for p in self.costumed if self.ref.line(p["species"]) == line]
                self._prepare(line, mins, natures, [], False, False, True)
                rows += self._sweep(most, budget / len(lines), seed, must, natures)
        rows.sort(key=lambda r: (-(r["count"] > r["have"]), -r["count"], r["steps"], r["line"]))
        return rows

    def _sweep(self, most, budget, seed, must, natures):
        kinds = [self.target] if self.costume else self.kinds
        size = lambda s: bin(s & (self.nat_bit - 1)).count("1")
        always = sum(1 << self.stats.index(s) for s in must) | (self.nat_bit if natures else 0)
        goals = [s | (self.cos_bit if self.costume else 0) for s in range(1, 2 * self.nat_bit if natures else self.nat_bit) if s & always == always]
        best, start, rng, bump, contested = {}, time.time(), random.Random(seed), 6_000, {}
        for turn in range(200):
            self._fill()
            clash = {}
            for kd in kinds:
                n, score = best.get(kd, (0, INF, None))[:2]
                masks = [s for s in goals if kd.breed[s] < INF and size(s) >= n]
                masks.sort(key=lambda s: (-size(s), kd.breed[s]))
                tries = 0
                for s in masks:
                    if size(s) < n or turn and tries == 6:
                        break
                    tries += 1
                    tree = self._read_bred(kd, s)
                    steps = tree and self._breeds(tree)
                    if tree and steps <= most and (size(s) > n or self._score(tree) < score):
                        n, score = size(s), self._score(tree)
                        best[kd] = (n, score, tree)
                    elif tries == 1:
                        free = self._Free()
                        self._read_bred(kd, s, free)
                        for x in set(free.seen):
                            if free.seen.count(x) > 1:
                                clash[x] = clash.get(x, 0) + 1
            if time.time() - start > budget:
                break
            for x in clash:
                contested[x] = contested.get(x, 0) + bump
            self.surcharge = dict(contested) if turn % 2 == 0 and seed == 7 else {
                p["id"]: contested.get(p["id"], 0) / 2 + rng.random() ** 2 * 40_000 for p in self.pokemon}
        rows = []
        for kd in kinds:
            line = next(iter(kd.lines))
            mons = [p for g in kd.owned.values() for p in g if p.get("costume") or not self.costume]
            n, score, tree = best.get(kd, (0, 0, None))
            rows.append({"line": self.ref.by_id[line]["name"], "final": [s for s in self.ref.lines[line] if not s["baby"]][-1]["name"], "owned": len(mons),
                         "have": max(size(self.has[p["id"]]) for p in mons),
                         "count": n, "stats": self._stats(tree["need"]) if tree else [], "steps": self._breeds(tree) if tree else 0, "score": score,
                         "plan": self.describe(tree, None) if tree else None})
        return rows

    def _breeds(self, tree):
        return 1 + self._breeds(tree["main"]) + self._breeds(tree["partner"]) if tree["how"] == "breed" else 0

    def _read_bred(self, kd, s, used=None):
        """Like _read, but the answer must be a new baby, not one already owned."""
        saved = kd.cand
        kd.cand = {g: [[] if x & s == s else c for x, c in enumerate(t)] for g, t in saved.items()}
        try:
            tree = self._start(kd, "A", s, set() if used is None else used)
        finally:
            kd.cand = saved
        return tree

    # ----------------------------------------------------------- description

    def _stats(self, need):
        return [st for i, st in enumerate(self.stats) if need >> i & 1]

    def describe(self, tree, species):
        steps, buys, trades, used = [], [], [], []

        def give(node):
            """-> plain dict for the screen, with the IV range each baby can land in."""
            kd, need = node["kind"], node["need"]
            d = {"how": node["how"], "gender": node["gender"], "stats": self._stats(need),
                 "nature": " / ".join(self.natures) if need & self.nat_bit else None,
                 "moves": [mv for i, mv in enumerate(self.moves) if need >> (self.mv_shift + i) & 1],
                 "hidden": bool(self.hidden and need & self.ha_bit), "costume": bool(self.costume and need & self.cos_bit), "teach": node["teach"]}
            if node["how"] == "own":
                p = node["pokemon"]
                s = self.ref.species[p["species"]]
                used.append(p["id"])
                if d["nature"]:
                    d["nature"] = p["nature"]
                d.update(id=p["id"], species=p["species"], account_id=p.get("account_id"), all_ivs=p["ivs"],
                         range=[[v, v] if v is not None else [0, 31] for v in (p["ivs"] or [None] * 6)],
                         evolve=not s["breeds"], grow=GROW.get(s["name"]), line=self.ref.line(p["species"]))
                return d
            if node["how"] == "buy":
                if kd is None:
                    label, line = "Ditto", None
                elif kd.source:
                    label, line = "%s that knows %s" % (" / ".join(kd.names[:4]), kd.move), None
                    d["moves"] = [kd.move]
                elif len(kd.lines) > 1:
                    label, line = " / ".join(self.ref.by_id[x]["name"] for x in sorted(kd.lines)[:4]), None
                else:
                    label, line = kd.label, next(iter(kd.lines), None)
                d.update(species=label, line=line, evolve=False,
                         range=[[self.mins[s], 31] if s in d["stats"] else [0, 31] for s in STATS])
                buys.append(d)
                return d
            a, b = give(node["main"]), give(node["partner"])
            if d["nature"]:
                d["nature"] = a["nature"] if node["items"][0] == "E" else b["nature"]
            items, rng = [], []
            for me, other, it in ((a, b, node["items"][0]), (b, a, node["items"][1])):
                if it == "E":
                    items.append("Everstone")
                elif it:
                    st = self.stats[it.bit_length() - 1]
                    i = STATS.index(st)
                    # Not worth 10k if the other parent is already good enough.
                    items.append(None if other["range"][i][0] >= self.mins[st] else POWER[st])
                else:
                    items.append(None)
            for i, st in enumerate(STATS):
                x, y = a["range"][i], b["range"][i]
                if items[0] == POWER[st]:
                    rng.append(x)
                elif items[1] == POWER[st]:
                    rng.append(y)
                else:
                    rng.append([min(x[0], y[0]), max(x[1], y[1])])
            line, kd = a["line"], node["kind"]
            if kd and kd.mother and line in kd.mother.lines:
                line = next(iter(kd.lines))        # the sister family's mother, with the other gender chosen
            name = self.ref.by_id[line]["name"] if line else a["species"] if a["species"].startswith("baby of") else "baby of " + a["species"]
            baby = self.ref.by_id[line] if line else None
            d.update(species=name, line=line, range=rng, items=items, fee=node["fee"], main=a, partner=b,
                     evolve=bool(baby and not baby["breeds"]), grow=GROW.get(name), step=len(steps) + 1)
            steps.append(d)
            return d

        root = give(tree)
        counts = {}
        for i in used:
            p = next(q for q in self.pokemon if q["id"] == i)
            counts[p.get("account_id")] = counts.get(p.get("account_id"), 0) + 1
        home = self.home if self.home in counts or not counts else None
        home = home or (max(counts, key=lambda a: counts[a]) if counts else self.home)
        for i in used:
            p = next(q for q in self.pokemon if q["id"] == i)
            if p.get("account_id") != home:
                trades.append({"id": i, "species": p["species"], "from": p.get("account_id"), "to": home})
        items = {}
        for s in steps:
            for it in s["items"]:
                if it:
                    items[it] = items.get(it, 0) + 1
        power = sum(n for k, n in items.items() if k != "Everstone")
        stones = items.get("Everstone", 0)
        fees = sum(s["fee"] for s in steps)
        return {"tree": root, "breeds": len(steps), "buys": buys, "trades": trades, "home": home, "items": items,
                "uses": used, "fees": fees, "stats": root["stats"], "nature": root["nature"],
                "moves": root["moves"], "hidden": root["hidden"], "costume": root["costume"],
                "cost": fees + power * self.prices["power_item"] + stones * self.prices["everstone"]}


# ------------------------------------------------------------- one exact pair

def can_pair(ref, a, b):
    """-> (problem or None, main parent, other parent)"""
    problem, main, other = fits(ref, a, b)
    if not problem and a.get("costume") and b.get("costume"):
        problem = "Two Pokémon with costumes can't breed together."
    elif not problem and other.get("costume") and ref.line(other["species"]) != ref.line(main["species"]):
        problem = "The baby wouldn't be a %s, so it can't get the costume, and the game doesn't allow that." % ref.by_id[ref.line(other["species"])]["name"]
    return problem, main, other


def fits(ref, a, b):
    """The same, leaving costumes aside."""
    sa, sb = ref.species[a["species"]], ref.species[b["species"]]
    for s in (sa, sb):
        if not s["breeds"]:
            return ("%s is a baby, so it has to evolve before it can breed. %s." % (s["name"], GROW[s["name"]]) if s["baby"]
                    else "%s can't breed." % s["name"]), a, b
    for p in (a, b):
        if gift(p):
            return "%s is a starter or a gift (15 in every IV), and those can't be bred." % p["species"], a, b
    if a.get("id") is not None and a.get("id") == b.get("id"):
        return "Pick two different Pokémon.", a, b
    if bool(a.get("shiny")) != bool(b.get("shiny")):
        return "A shiny can only breed with another shiny.", a, b
    if sa["name"] == "Ditto" and sb["name"] == "Ditto":
        return "Two Ditto can't breed.", a, b
    if sa["name"] == "Ditto":
        return None, b, a
    if sb["name"] == "Ditto":
        return None, a, b
    if sa["male"] is None or sb["male"] is None:
        if ref.line(sa["name"]) == ref.line(sb["name"]):
            return None, a, b
        return "Genderless Pokémon only breed with their own family or Ditto.", a, b
    if not set(sa["groups"]) & set(sb["groups"]):
        return "They don't share an egg group.", a, b
    if {a.get("gender"), b.get("gender")} != {"M", "F"}:
        return "They need to be one male and one female.", a, b
    return (None, a, b) if a["gender"] == "F" else (None, b, a)


def pair_odds(ref, a, b, item_a=None, item_b=None, mins=None):
    """Exact IV odds for one breed.

    Normal pairs: 3 IVs pass, 3 average. Shiny pairs: 4 pass, 2 of them always
    from the better parent, and 2 average. Power items take up a normal pass."""
    problem, main, other = can_pair(ref, a, b)
    if problem:
        return {"problem": problem}
    if any(v is None for v in a["ivs"] + b["ivs"]):
        return {"problem": "Both Pokémon need all six IVs filled in."}
    if item_a and item_a == item_b:
        return {"problem": "Both parents can't usefully hold the same item."}
    forced = {}
    for who, it in ((a, item_a), (b, item_b)):
        for i, st in enumerate(STATS):
            if it == POWER[st]:
                forced[i] = who["ivs"][i]
    free = [i for i in range(6) if i not in forced]
    # (stats taken from the better parent, stats taken from either parent)
    better = list(combinations(free, 2)) if a.get("shiny") else [()]
    picks = [(best, pick) for best in better for pick in
             combinations([i for i in free if i not in best], (2 if a.get("shiny") else 3) - len(forced))]
    dist = [{} for _ in range(6)]
    success = 0.0
    for best, pick in picks:
        p_all = 1.0
        for i in range(6):
            x, y = a["ivs"][i], b["ivs"][i]
            opts = [(forced[i], 1.0)] if i in forced else [(max(x, y), 1.0)] if i in best \
                else [(x, .5), (y, .5)] if i in pick else [((x + y) // 2, 1.0)]
            for v, p in opts:
                dist[i][v] = dist[i].get(v, 0) + p / len(picks)
            if mins and STATS[i] in mins:
                p_all *= sum(p for v, p in opts if v >= mins[STATS[i]])
        success += p_all / len(picks)
    line = ref.line(main["species"])
    base = ref.by_id[line]
    babies = [base["name"]] + [ref.by_id[v if line == k else k]["name"] for k, v in SIBLING_MOTHER.items() if line in (k, v)]
    known = set(a.get("moves") or []) | set(b.get("moves") or [])
    # Any parent of the baby's own family passes it (developers' changelog, 24 June 2022).
    hidden = any(p.get("hidden") and p["species"] != "Ditto" and ref.line(p["species"]) == line for p in (main, other))
    nature = a.get("nature") if item_a == "Everstone" else b.get("nature") if item_b == "Everstone" else None
    return {"problem": None, "baby": " or ".join(babies), "main": main["id"], "nature": nature,
            "egg_moves": sorted(known & ref.egg_moves(line)),
            "shiny": bool(a.get("shiny")), "hidden": hidden, "alpha": bool(a.get("alpha") and b.get("alpha")), "costume": bool(a.get("costume") or b.get("costume")),
            "dist": [sorted(([v, round(p, 4)] for v, p in d.items()), reverse=True) for d in dist],
            "success": round(success, 4) if mins else None}
