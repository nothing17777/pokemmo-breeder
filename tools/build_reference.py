"""Build data/reference.json.

    python3 tools/build_reference.py "/path/to/White.nds"

Egg groups and spellings come from breedsim, flags and names from PokeAPI's
CSVs, and egg moves / level-up moves / TMs / abilities from your own Gen 5 ROM.
The ROM is only read; nothing but ids ends up in the output. The app itself
only needs reference.json, so this rarely has to be run again.
"""
import csv, json, struct, sys
from pathlib import Path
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
    kind = {int(r["id"]): int(r["type_id"]) for r in rows("moves.csv")}
    ref = {"species": out, "move_types": {m: TYPES[kind[k] - 1 if kind[k] <= 17 else 0] for k, m in sorted(moves.items()) if k <= 559}, "moves": sorted({m for k, m in moves.items() if k <= 559}),
           "abilities": sorted({a for k, a in abilities.items() if k <= 164})}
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
