"""Build data/reference.json.

    python3 tools/build_reference.py "/path/to/White.nds"

Egg groups and spellings come from breedsim, flags and names from PokeAPI's
CSVs, and stats and types from your own Gen 5 ROM, which is only read.

Moves and abilities are PokeMMO's own. In the game press Settings, Utilities,
Dump Moddable Resources, and put the dump.zip it makes in data/source/pokemmo-dump.
Do that again after an update that changes moves.
"""
import csv, json, struct, sys, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.reference import ALIASES, key
from nds import files, narc

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "source"
GROUPS = {"monster": "Monster", "water1": "WaterA", "water2": "WaterB", "water3": "WaterC",
          "bug": "Bug", "flying": "Flying", "ground": "Field", "fairy": "Fairy", "plant": "Plant",
          "humanshape": "Humanoid", "mineral": "Mineral", "indeterminate": "Chaos", "ditto": "Ditto",
          "dragon": "Dragon", "no-eggs": "Undiscovered"}
# Babies that only hatch when a parent holds the matching incense.
INCENSE = {298: "Sea Incense", 360: "Lax Incense", 406: "Rose Incense", 433: "Pure Incense",
           438: "Rock Incense", 439: "Odd Incense", 440: "Luck Incense", 446: "Full Incense",
           458: "Wave Incense"}
NEVER = {201, 292}  # Unown, Shedinja. Nidorina and Nidoqueen do breed in PokeMMO, unlike the original games
# Gen 5 TM01-TM95 then HM01-HM06, as move ids, in the ROM's bit order.
TMS = [468,337,473,347,46,92,258,339,474,237,241,269,58,59,63,113,182,240,477,219,218,76,479,85,87,
       89,216,91,94,247,280,104,115,482,53,188,201,126,317,332,259,263,488,156,213,168,490,496,497,
       315,502,411,412,206,503,374,451,507,510,511,261,512,373,153,421,371,514,416,397,148,444,521,
       86,360,14,522,244,523,524,157,404,525,526,398,138,447,207,365,369,164,430,433,528,249,555,
       15,19,57,70,127,291]

TYPES = "Normal Fighting Flying Poison Ground Rock Bug Ghost Steel Fire Water Grass Electric Psychic Ice Dragon Dark".split()


def rows(name):
    with open(SRC / "pokeapi" / name, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def english(name, key):
    return {int(r[key]): r["name"] for r in rows(name) if r["local_language_id"] == "9"}


# Moves that hit harder than their listed power: several hits, or a condition raids meet.
STRONG = {"Assurance", "Hex", "Brine", "Icicle Spear", "Rock Blast", "Bullet Seed", "Pin Missile", "Bonemerang", "Tail Slap", "Dual Chop"}
# Strong on paper only: they faint the user, need a sleeping target, get interrupted, or use the target's own Attack.
WEAK = {"Explosion", "Self-Destruct", "Dream Eater", "Focus Punch", "Foul Play", "Snore", "Synchronoise", "Last Resort"}


def game_ids(game, skills, moves, abilities):
    """{the game's own number: name}, so an export is read the same whatever language the game is in."""
    spell, names = {key(m): m for m in moves}, {key(a): a for a in abilities}
    spell.update(ALIASES)
    return {"move_ids": {**{m["id"]: spell[key(m["name"])] for m in skills if key(m["name"]) in spell}, 883: "Snowscape"},     # has a second number in players' exports
            "ability_ids": {a["id"]: names[key(a["name"])] for g in game for a in g["abilities"] if key(a["name"]) in names}}


# What PokeMMO's event costumes are called, by the family that has them. Its files flag them but leave out the name.
COSTUMES = {4: "Royal", 52: "Ninja", 143: "Santa", 147: "Winter", 215: "Vampire", 234: "Rudolph", 443: "Pirate", 447: "Pharaoh", 459: "Xmas Tree"}


def costumes(out, game):
    """Mark the species that can wear one. It's always their form number 1. Ones the game hasn't given out yet are left alone."""
    for s in out:
        worn = [f for f in next(g for g in game if g["id"] == s["id"]).get("forms") or () if f.get("is_costume") and f.get("is_released")]
        assert all(f["form_id"] == 1 for f in worn)
        s.pop("costume", None)
        if worn:
            s["costume"] = COSTUMES[143 if s["id"] == 446 else s["base"]]


def as_in_game(out, moves, abilities):
    """Replace the Gen 5 moves and abilities with what the PokeMMO client says."""
    with zipfile.ZipFile(SRC / "pokemmo-dump" / "dump.zip") as z:
        game = {m["id"]: m for m in json.loads(z.read("info/monsters.json"))}
        skills = json.loads(z.read("info/skills.json"))
    spell = {key(m): m for m in moves}
    spell.update(ALIASES)
    names = {key(a): a for a in abilities}
    for s in out:
        g, learn = game[s["id"]], {}
        level = {}
        for m in g["moves"]:
            name = spell[key(m["name"])]
            learn.setdefault(m["type"], {})[name] = 1
            if m["type"] == "level":
                level[name] = min(m["level"], level.get(name, 101))
        kinds = {"level", "TM??", "TUTOR", "EGG", "EGG & ITEM", "PREVO", "EVOLVE", "SPECIAL"}
        assert set(learn) <= kinds, set(learn) - kinds
        first, second, hidden = [None if a["name"] == "--" else names.setdefault(key(a["name"]), a["name"]) for a in g["abilities"]]
        s.update(level=level, tm=list(learn.get("TM??", ())), tutor=list(learn.get("TUTOR", ())), grow=list(learn.get("EVOLVE", ())), before=list(learn.get("PREVO", ())),
                 egg=list(learn.get("EGG", ())) + list(learn.get("EGG & ITEM", ())), egg_item=list(learn.get("EGG & ITEM", ())), special=list(learn.get("SPECIAL", ())),
                 abilities=list(dict.fromkeys(a for a in (first, second) if a)), hidden=hidden if hidden not in (first, second) else None)
    kinds, strong = {}, {}
    for m in skills:
        if key(m["name"]) in spell:        # the rest belong to event bosses
            name, side = spell[key(m["name"])], {"Physical": "atk", "Special": "spa"}.get(m["skill_damage_type"])
            kinds[name] = m["type"].title()
            if side and (m["base_power"] >= 75 or name in STRONG) and name not in WEAK:
                strong[name] = side
    return sorted(names.values()), kinds, strong


def main(rom):
    data, table = files(rom)
    get = lambda k: narc(data[slice(*table[k])])
    personal, levelup, egg = get("a/0/1/6"), get("a/0/1/8"), get("a/1/2/3")
    moves, abilities = english("move_names.csv", "move_id"), english("ability_names.csv", "ability_id")
    moves = {k: "Snowscape" if m == "Hail" else m for k, m in moves.items()}     # PokeMMO renamed it
    meta = {int(r["id"]): r for r in rows("pokemon_species.csv") if int(r["id"]) <= 649}
    sim = {m["id"]: m for m in json.loads((SRC / "breedsim/monster.json").read_text())}
    gname = {r["id"]: GROUPS.get(r["identifier"], "Undiscovered") for r in rows("egg_groups.csv")}
    api_groups = {}
    for r in rows("pokemon_egg_groups.csv"):
        api_groups.setdefault(int(r["species_id"]), []).append(gname[r["egg_group_id"]])

    def base(i):
        while True:
            up = meta[i]["evolves_from_species_id"]
            if not up or int(up) not in meta or int(up) in INCENSE:
                return i
            i = int(up)

    stat = {(int(r["pokemon_id"]), int(r["stat_id"])): int(r["base_stat"]) for r in rows("pokemon_stats.csv")}
    out = []
    for i, m in sorted(meta.items()):
        p = personal[i]
        name = sim[i]["name"] if i in sim else m["identifier"].replace("-", " ").title()
        groups = sorted(set(sim[i]["eggGroups"] if i in sim else api_groups.get(i, ["Undiscovered"])))
        legend = m["is_legendary"] == "1" or m["is_mythical"] == "1"
        baby = m["is_baby"] == "1"
        if baby:
            groups = ["Undiscovered"]
        rate = int(m["gender_rate"])
        lv = struct.unpack("<%dH" % (len(levelup[i]) // 2), levelup[i])
        lvl = {}
        for mv, at in zip(lv[::2], lv[1::2]):
            if mv != 0xFFFF and mv in moves:
                lvl.setdefault(moves[mv], at)
        eggs = struct.unpack("<%dH" % (len(egg[i]) // 2), egg[i])
        bits = int.from_bytes(p[40:56], "little")
        reg = list(dict.fromkeys(abilities[a] for a in p[24:26] if a))
        hidden = abilities.get(p[26])
        out.append({
            "id": i, "name": name, "groups": groups,
            "male": None if rate < 0 else (8 - rate) / 8,
            "breeds": not (legend or baby or i in NEVER or groups == ["Undiscovered"]),
            "baby": baby, "incense": INCENSE.get(i), "base": base(i),
            "from": int(m["evolves_from_species_id"] or 0) or None,
            "abilities": reg, "hidden": hidden if hidden and hidden not in reg else None,
            "egg": [moves[x] for x in eggs[1:1 + eggs[0]]], "level": lvl,
            "tm": [moves[t] for n, t in enumerate(TMS) if bits >> n & 1],
            "atk": stat[i, 2], "spa": stat[i, 4], "stats": [stat[i, k] for k in range(1, 7)],
            "types": list(dict.fromkeys([TYPES[p[6]], TYPES[p[7]]])),
        })
    known, types, strong = as_in_game(out, {m for k, m in moves.items() if k <= 559}, {a for k, a in abilities.items() if k <= 164})
    ref = {"species": out, "move_types": types, "strong": strong, "moves": sorted({m for k, m in moves.items() if k <= 559}),
           "abilities": known}
    with zipfile.ZipFile(SRC / "pokemmo-dump" / "dump.zip") as z:
        costumes(out, json.loads(z.read("info/monsters.json")))
        ref.update(game_ids(json.loads(z.read("info/monsters.json")), json.loads(z.read("info/skills.json")), ref["moves"], known))
    (ROOT / "data" / "reference.json").write_text(json.dumps(ref, ensure_ascii=False, separators=(",", ":")))
    print(len(out), "species")
    # The ROM and the community list are independent, so disagreements are worth seeing.
    for s in out:
        r = personal[s["id"]][18]
        rom_male = None if r == 255 else 1.0 if r == 0 else 0.0 if r == 254 else round(8 - (r + 1) / 32) / 8
        if rom_male != s["male"]:
            print("gender differs", s["name"], rom_male, s["male"])


if __name__ == "__main__":
    main(sys.argv[1])
