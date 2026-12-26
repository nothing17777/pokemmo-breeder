"""Makes web/lang/names-<code>.js, the official names of Pokemon, moves, abilities, natures and items: python3 tools/build_languages.py

Names come from PokeAPI's CSVs in data/source/pokeapi. Portuguese has no official ones, so players there
see the English names, as in the game. The sentences themselves are in web/lang/<code>.js and written by hand.
"""
import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "data/source/pokeapi", ROOT / "web/lang"
IDS = {"es": 7, "pt-BR": 13, "fr": 5, "de": 6, "it": 8, "zh": 12}
TYPES = "Normal Fire Water Electric Grass Ice Fighting Poison Ground Flying Psychic Bug Rock Ghost Dragon Dark Steel".split()
GROUPS = "Monster|WaterA|WaterB|WaterC|Bug|Flying|Field|Fairy|Plant|Humanoid|Mineral|Chaos|Ditto|Dragon|Undiscovered|Genderless".split("|")
WORDS = {     # types, then egg groups in the game's own words, in the order above
    "es": ("Normal Fuego Agua Eléctrico Planta Hielo Lucha Veneno Tierra Volador Psíquico Bicho Roca Fantasma Dragón Siniestro Acero",
           "Monstruo|Agua A|Agua B|Agua C|Bicho|Volador|Terreno|Hada|Planta|Humanoide|Mineral|Caos|Ditto|Dragón|No puede criar|Sin género"),
    "pt-BR": ("Normal Fogo Água Elétrico Planta Gelo Lutador Venenoso Terrestre Voador Psíquico Inseto Pedra Fantasma Dragão Sombrio Aço",
              "Monstro|Água A|Água B|Água C|Inseto|Voador|Campestre|Fada|Planta|Humanoide|Mineral|Caos|Ditto|Dragão|Não pode procriar|Sem gênero"),
    "fr": ("Normal Feu Eau Électrik Plante Glace Combat Poison Sol Vol Psy Insecte Roche Spectre Dragon Ténèbres Acier",
           "Monstre|Eau A|Eau B|Eau C|Insecte|Vol|Terrain|Fée|Plante|Humanoïde|Minéral|Chaos|Métamorph|Dragon|Ne peut pas se reproduire|Asexué"),
    "de": ("Normal Feuer Wasser Elektro Pflanze Eis Kampf Gift Boden Flug Psycho Käfer Gestein Geist Drache Unlicht Stahl",
           "Monster|Wasser A|Wasser B|Wasser C|Käfer|Flug|Feld|Fee|Pflanze|Humanotyp|Mineral|Chaos|Ditto|Drache|Kann nicht züchten|Geschlechtslos"),
    "it": ("Normale Fuoco Acqua Elettro Erba Ghiaccio Lotta Veleno Terra Volante Psico Coleottero Roccia Spettro Drago Buio Acciaio",
           "Mostro|Acqua A|Acqua B|Acqua C|Coleottero|Volante|Campo|Folletto|Pianta|Umanoide|Minerale|Caos|Ditto|Drago|Non accoppiabile|Senza genere"),
    "zh": ("一般 火 水 电 草 冰 格斗 毒 地面 飞行 超能力 虫 岩石 幽灵 龙 恶 钢",
           "怪兽|水1|水2|水3|虫|飞行|陆上|妖精|植物|人形|矿物|不定形|百变怪|龙|未发现|无性别"),
}
# Moves the game calls something else than the original games did, in its own words.
OWN = {"Snowscape": {"es": "Paisaje Nevado", "pt-BR": "Paisagem nevada", "fr": "Chute de Neige", "de": "Schneelandschaft", "it": "Vista Innevata", "zh": "雪景"}}


def names(file, key, lang, want):
    found = {}
    with open(SRC / file, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["local_language_id"] in ("9", str(lang)):
                found.setdefault(r[key], {})[int(r["local_language_id"])] = r["name"]
    simple = lambda s: "".join(c for c in s.lower() if c.isalnum() or c in "♀♂")
    by = {simple(d[9]): d.get(lang) for d in found.values() if 9 in d}
    return {n: by[simple(n)] for n in want if by.get(simple(n)) and by[simple(n)] != n}, [n for n in want if simple(n) not in by]


if __name__ == "__main__":
    ref = json.loads((ROOT / "data/reference.json").read_text(encoding="utf-8"))
    species = ref["species"].values() if isinstance(ref["species"], dict) else ref["species"]
    from sys import path; path.insert(0, str(ROOT))
    from app.reference import NATURES, POWER, Reference
    groups = {g for s in species for g in s["groups"]}
    assert groups <= set(GROUPS), groups - set(GROUPS)
    items = ["Everstone", *POWER.values(), *sorted({s["incense"] for s in species if s.get("incense")})]
    for code, lang in IDS.items():
        out, missing = {}, []
        for part, file, key, want in (("species", "pokemon_species_names.csv", "pokemon_species_id", [s["name"] for s in species]),
                                      ("moves", "move_names.csv", "move_id", ref["moves"]), ("abilities", "ability_names.csv", "ability_id", ref["abilities"]),
                                      ("natures", "nature_names.csv", "nature_id", list(NATURES)), ("items", "item_names.csv", "item_id", items)):
            out[part], lost = names(file, key, lang, list(want))
            missing += lost
        types, eggs = WORDS[code]
        out["types"], out["groups"] = dict(zip(TYPES, types.split())), dict(zip(GROUPS, eggs.split("|")))
        assert len(types.split()) == 17 and len(eggs.split("|")) == len(GROUPS), code
        out["moves"].update({m: w[code] for m, w in OWN.items()})
        (OUT / ("names-%s.js" % code)).write_text("window.NAMES = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
        print(code, {k: len(v) for k, v in out.items()}, "no other name for:", [m for m in missing if m not in OWN])
