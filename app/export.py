"""Read the game's own export: Settings, Utilities, Dump Moddable Resources makes a dump.zip.

Its data/monsters.json lists the Pokemon of the character that made it, exactly
as the game knows them, so nothing here has to be guessed or checked by eye.
"""
import collections
import json
import os
import subprocess
import sys
import zipfile

from . import game
from .reference import ALIASES, NATURES, key

COSTUME = 1                   # the form number of an event costume, on species that have one
FIRST_NATURE = 180000         # the game's number for Hardy; the others follow in the usual order
MOST = 200 * 1024 * 1024       # bytes; a real one is about 1.5 MB
HELP = "In the game, open Settings, Utilities, Dump Moddable Resources and press Run Utility. Tick Possessed Pokémon, press Yes, then use the dump.zip it makes."
WHERE = ("dump/resources/dump.zip", "dump/dump.zip")        # inside PokeMMO's own folder; only this one file is read


class ExportError(ValueError):
    pass


def ready(homes=None):
    """The newest export the game has made on this computer -> (path, when) or None."""
    found = []
    for p in (d / w for d in (game.folders() if homes is None else homes) for w in WHERE):
        try:
            found.append((os.stat(p).st_mtime, p))
        except OSError:
            pass
    return (max(found)[1], max(found)[0]) if found else None


def show():
    """Open the export's folder in Finder or File Explorer, with the file picked out if it's there."""
    there = ready()
    spot = there[0] if there else next((p for d in game.folders() for p in (d / "dump/resources", d / "dump", d) if p.is_dir()), None)
    if not spot:
        raise ExportError("I can't find PokeMMO on this computer. Open the game, leave it running and try again.")
    if os.name == "nt":       # Explorer wants the quotes around the path only
        subprocess.Popen('explorer /select,"%s"' % spot if there else 'explorer "%s"' % spot)
    else:
        subprocess.Popen((["open", "-R"] if there else ["open"]) + [str(spot)] if sys.platform == "darwin" else ["xdg-open", str(spot.parent if there else spot)])
    return bool(there)


def load(path):
    if not zipfile.is_zipfile(path):
        raise ExportError("That isn't the game's export. " + HELP)
    try:
        with zipfile.ZipFile(path) as z:
            info = next((i for i in z.infolist() if i.filename.endswith("data/monsters.json")), None)
            if not info or info.file_size > MOST:
                raise ExportError("There's no list of your Pokémon in that file. " + HELP)
            data = json.loads(z.read(info))
    except (zipfile.BadZipFile, ValueError, EOFError, OSError) as e:
        if isinstance(e, ExportError):
            raise
        raise ExportError("That file is damaged. Make a new one. " + HELP)
    if not isinstance(data, dict):
        raise ExportError("There's no list of your Pokémon in that file. " + HELP)
    return data


def lists(data):
    """The PC, party and battle boxes. The same Pokemon can be in several of them."""
    for part in data.values():
        for group in part.values() if isinstance(part, dict) else [part]:
            if isinstance(group, list):
                yield from (m for m in group if isinstance(m, dict))


def read(path, ref):
    """-> {found: [draft], skipped: [name], names: [[OT, how many]]}. The file doesn't say which name is the character's own."""
    species, moves = {key(n): n for n in ref.species}, {key(n): n for n in ref.moves}
    moves.update(ALIASES)
    abilities = {key(n): n for n in ref.abilities}
    by_id, natures = {i: s["name"] for i, s in ref.by_id.items()}, {FIRST_NATURE + i: n for i, n in enumerate(NATURES)}
    # The names are in the language of the player's game, the numbers never change. So the number comes first.
    pick = lambda numbers, number, names, name: numbers.get(number) or names[key(name)]
    found, skipped, unread = {}, [], []
    for m in lists(load(path)):
        uid = str(m.get("object_id") or "")
        if uid and (uid in found or uid in unread):
            continue
        try:
            six = lambda k: [int(v) for v in m[k].split("/")]
            name = pick(by_id, m.get("species_id"), species, m["species_name"])
            known = [pick(ref.move_ids, x.get("move_id"), moves, x["move_name"]) for x in m["moves"]]
            nature = natures.get(m.get("nature_string_id")) or m["nature_name"].split()[0]        # text mods add to the name, like "Jolly [+Spe|-SpA]"
            if nature not in NATURES or len(six("ivs")) != 6 or len(six("evs")) != 6:
                raise ValueError
            found[uid or len(found)] = {
                "species": name, "level": int(m["level"]), "gender": {0: "M", 1: "F"}.get(m["gender"], "N"), "nature": nature,
                "ability": ref.ability_ids.get(m.get("ability_id")) or abilities.get(key(m["ability_name"])), "hidden": bool(m["hidden_ability"]), "ivs": six("ivs"), "evs": six("evs"),
                "moves": known, "shiny": bool(m["shiny"] or m.get("secret_shiny")), "alpha": bool(m["alpha"]), "costume": m.get("form_id") == COSTUME and bool(ref.species[name].get("costume")), "ot": m.get("ot") or None, "uid": uid or None,
                "hatched": bool((m.get("capture_data") or {}).get("is_hatched"))}
        except (KeyError, ValueError, TypeError, AttributeError):
            skipped.append(str(m.get("species_name") or "unnamed"))
            unread.append(uid)
    names = collections.Counter(d["ot"] for d in found.values() if d["ot"])
    return {"found": list(found.values()), "skipped": skipped, "names": names.most_common(12), "unread": unread}
