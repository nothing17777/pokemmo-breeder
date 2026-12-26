"""Copy Pokemon out of the old PokemmoBreedingTool database (opened read-only).

    python3 tools/import_old.py /path/to/pokemmo.db "Account name"
"""
import json, sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.reference import ROOT, STATS, Reference, key
from app.store import Store

ref = Reference()
store = Store(ROOT / "data" / "my-pokemon.db", ref)
old = sqlite3.connect("file:%s?mode=ro" % sys.argv[1].replace(" ", "%20"), uri=True)
old.row_factory = sqlite3.Row
if any(a["name"] == sys.argv[2] for a in store.accounts()):
    sys.exit("That account already exists; nothing imported.")
acc = store.save_account(sys.argv[2])
moves = {key(m): m for m in ref.moves}
n = 0
for r in old.execute("SELECT * FROM pokemon"):
    known = [moves[key(m)] for m in json.loads(r["moves"] or "[]") if key(m) in moves]
    store.save_pokemon(dict(account_id=acc, species=r["species"], gender=r["gender"], nature=r["nature"],
                            ability=r["ability"], level=r["level"], ivs=[r["iv_" + s] for s in STATS], moves=known,
                            hidden=r["is_hidden_ability"], shiny=r["is_shiny"] or r["is_secret_shiny"], alpha=r["is_alpha"]))
    n += 1
print("imported", n)
