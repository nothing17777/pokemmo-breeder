"""Species facts, read once from data/reference.json."""
import json
import re
import unicodedata
from pathlib import Path

from .places import ROOT

STATS = ("hp", "atk", "def", "spa", "spd", "spe")
STAT_NAMES = {"hp": "HP", "atk": "Attack", "def": "Defense", "spa": "Sp. Atk", "spd": "Sp. Def", "spe": "Speed"}
POWER = {"hp": "Power Weight", "atk": "Power Bracer", "def": "Power Belt",
         "spa": "Power Lens", "spd": "Power Band", "spe": "Power Anklet"}
_N = ("Hardy Lonely Brave Adamant Naughty Bold Docile Relaxed Impish Lax Timid Hasty Serious Jolly Naive "
      "Modest Mild Quiet Bashful Rash Calm Gentle Sassy Careful Quirky").split()
_O = ("atk", "def", "spe", "spa", "spd")
NATURES = {n: ((_O[i // 5], _O[i % 5]) if i // 5 != i % 5 else (None, None)) for i, n in enumerate(_N)}
# How each baby grows into something that can breed.
GROW = {"Tyrogue": "Level 20. Attack above Defense makes Hitmonlee, below makes Hitmonchan, equal makes Hitmontop",
        "Smoochum": "Level 30", "Elekid": "Level 30", "Magby": "Level 30", "Wynaut": "Level 15",
        "Pichu": "High happiness", "Cleffa": "High happiness", "Igglybuff": "High happiness", "Togepi": "High happiness",
        "Azurill": "High happiness", "Munchlax": "High happiness", "Budew": "High happiness, by day",
        "Riolu": "High happiness, by day", "Chingling": "High happiness, by night",
        "Bonsly": "Level up while it knows Mimic", "Mime Jr": "Level up while it knows Mimic",
        "Happiny": "Level up holding an Oval Stone, by day", "Mantyke": "Level up with a Remoraid in the party"}
# A mother of the first line can also hatch the second.
SIBLING_MOTHER = {32: 29, 313: 314}


# Cyrillic letters the text reader mixes up with the Latin ones they look like.
LOOKALIKE = str.maketrans("АВЕЅІКМНОРСТХаеорсухіѕј", "ABESIKMHOPCTXaeopcyxisj")


def key(text):
    text = text.translate(LOOKALIKE)
    text = text.replace("♀", "f").replace("♂", "m")
    text = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z0-9]", "", text.lower())


# Moves the client's files spell in an older way than the game shows them.
ALIASES = {"faintattack": "Feint Attack", "hijumpkick": "High Jump Kick", "smellingsalt": "Smelling Salts", "visegrip": "Vise Grip", "vicegrip": "Vise Grip", "hail": "Snowscape"}


FIVE_NATURES = {"Jolly": "atk", "Adamant": "atk", "Timid": "spa", "Modest": "spa"}      # 5x31 attackers, one choice each


def raider_natures(attack):
    """What a new raider is bred with: raises the attack it uses without lowering Speed, or raises Speed and lowers the other attack."""
    return [n for n, (up, down) in NATURES.items() if up == attack and down != "spe" or up == "spe" and down == ("spa" if attack == "atk" else "atk")]


def raid_natures(attack):
    """Natures that raise this attack or Speed and lower neither."""
    return [n for n, (up, down) in NATURES.items() if up in (attack, "spe") and down not in (attack, "spe")]


def raid(p, least=30):
    """"physical", "special" or None: a finished raid Pokemon, by the player's own rule.

    Speed and one attack at `least` or better, with a nature that raises either of
    those two and lowers neither. Ditto is breeding stock whatever its IVs.
    What the player marked by hand comes first.
    """
    if p.get("raider"):
        return p["raider"] if p["raider"] in ("physical", "special") else None
    iv = dict(zip(STATS, p["ivs"]))
    if p["species"] == "Ditto" or (iv["spe"] or 0) < least:
        return None
    for attack, name in (("atk", "physical"), ("spa", "special")):
        if (iv[attack] or 0) >= least and p.get("nature") in raid_natures(attack):
            return name
    return None


# What players bring to set up a raid, from two PokeMMO forum guides (topics 191251 and 191280).
SETUP = {"Tailwind", "Haze", "Defog", "Reflect", "Light Screen", "Gravity", "Heal Block", "Fake Tears", "Screech", "Trick Room", "Skill Swap",
         "Safeguard", "Wide Guard", "Wonder Room", "Mist", "Memento", "Soak", "Sweet Scent", "Scary Face", "Captivate"}


def support(p):
    """Can it set up a raid for the others? Prankster moves first, so it counts whatever it knows now.
    Anything else needs two of the moves, and the level for the lowest raid. The player's own mark comes first."""
    if p.get("raider") in ("support", "no"):
        return p["raider"] == "support"
    return p.get("ability") == "Prankster" or (p.get("level") or 0) >= 60 and len(SETUP & set(p["moves"])) >= 2


def final_stats(s, level, nature, ivs, evs):
    """The six stats the game shows for a Pokemon."""
    up, down = NATURES[nature]
    out = []
    for i, (st, base) in enumerate(zip(STATS, s["stats"])):
        x = (2 * base + ivs[i] + evs[i] // 4) * level // 100
        out.append(x + level + 10 if i == 0 else (x + 5) * (110 if st == up else 90 if st == down else 100) // 100)
    if s["name"] == "Shedinja":
        out[0] = 1
    return out


def gift(p):
    """A starter or a gift: the game gives them 15 in every IV, and they can't be bred or traded."""
    return list(p.get("ivs") or ()) == [15] * 6


def trained(p):
    """EV trained, so somebody's finished Pokemon. The game's limit is 510; catching and levelling alone stays well under 400."""
    return sum(p.get("evs") or [0]) >= 400


class Reference:
    def __init__(self, path=ROOT / "data" / "reference.json"):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        self.species = {s["name"]: s for s in raw["species"]}
        self.by_id = {s["id"]: s for s in raw["species"]}
        self.move_types, self.strong = raw["move_types"], raw["strong"]
        self.moves, self.abilities = raw["moves"], raw["abilities"]
        self.move_ids, self.ability_ids = ({int(k): n for k, n in raw[part].items()} for part in ("move_ids", "ability_ids"))      # the game's own numbers
        self.lines = {}
        for s in raw["species"]:
            self.lines.setdefault(self.line(s["name"]), []).append(s)

    def line(self, name):
        """Id a species breeds as. An incense baby belongs to its parent's line."""
        s = self.species[name]
        if s["incense"]:
            return next(t["id"] for t in self.by_id.values() if t["from"] == s["id"])
        return s["base"]

    def costume(self, line):
        """The costume this family can wear, e.g. "Pirate", or None. All of a family have the same one."""
        return self.by_id[line].get("costume")

    def breedable(self, line):
        return [s for s in self.lines[line] if s["breeds"]]

    @staticmethod
    def power(s, stat):
        """Base Attack or Sp. Attack, counting the abilities that double Attack."""
        double = stat == "atk" and {"Huge Power", "Pure Power"} & {*s["abilities"], s["hidden"]}
        return s[stat] * (2 if double else 1)

    def hits(self, p):
        """{type: move} for the strong moves it knows on the side it attacks from, whatever its own types."""
        s, role, out = self.species.get(p["species"]), raid(p), {}
        if not s:
            return out
        side = {"physical": ("atk",), "special": ("spa",)}.get(role)
        if not side:
            top = max(self.power(s, "atk"), self.power(s, "spa"))
            side = [k for k in ("atk", "spa") if self.power(s, k) >= max(80, 0.9 * top)]
        for m in p["moves"]:
            if self.strong.get(m) in side:
                out.setdefault(self.move_types[m], m)
        return out

    def attackers(self, line, stat):
        """Fully evolved members that attack from this side ("atk" or "spa"), strongest first.

        A side counts if its base stat is at least 80 and within 10% of the other one."""
        grown = {s["from"] for s in self.lines[line]}
        power = self.power
        other = "spa" if stat == "atk" else "atk"
        fit = [s for s in self.breedable(line) if s["id"] not in grown
               and power(s, stat) >= 80 and power(s, stat) >= 0.9 * power(s, other)]
        return [s["name"] for s in sorted(fit, key=lambda s: -power(s, stat))]

    def groups(self, line):
        return frozenset(g for s in self.breedable(line) for g in s["groups"])

    def male(self, line):
        return self.by_id[line]["male"]

    def egg_moves(self, line):
        s = self.by_id[line]
        found = set(s["egg"])
        for t in self.lines[line]:       # e.g. Munchlax carries moves for Snorlax
            if t["incense"]:
                found |= set(t["egg"])
        return found

    def natural(self, line, upto=None):
        """Moves the line learns by itself or can be taught. `upto` limits it to one species' own path."""
        members = self.lines[line]
        if upto:
            path, s = [], self.species[upto]
            while s:
                path.append(s)
                s = self.by_id.get(s["from"])
            members = path
        out = set()
        for s in members:
            out |= self.taught(s)
        return out

    @staticmethod
    def taught(s):
        return {*s["level"], *s["tm"], *s["tutor"], *s["grow"], *s["before"]}
