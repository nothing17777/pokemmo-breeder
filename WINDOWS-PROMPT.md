# Prompt for Claude on the Windows computer

Get the code, open Claude in the `pokemmo-breeder` folder, and say: **Read WINDOWS-PROMPT.md and do what it says.**

```
git clone -b v2 https://github.com/nothing17777/pokemmo-breeder.git
```

(Already have a copy? `git fetch`, then `git switch v2`, then `git pull`.)

---

You are working on PokeMMO Breeder on a Windows computer. It was written and tested on a Mac. Read `README.md` first. The `v2` branch has the released version (1.3.0), a fix for the import, and the unreleased version 2.0.

## Why you are here

A Windows player reported that the app says there are no Pokémon in their `dump.zip`. They followed the steps, and both the installed app and the browser version said it. Their file, the game's language and the exact message aren't known yet.

What was found on the Mac:

- Version 1.3.0 recognised species, moves and natures only by their English names. With translated names it skips every Pokémon and says "There are no Pokémon in that file."
- The commit "Import: read the game's export by its numbers" fixes that in `read()` in `app/export.py`, using `species_id`, `move_id`, `ability_id` and `nature_string_id`.
- This was tried with English dumps whose names were swapped for Spanish, French, German, Italian and Chinese ones. **No real dump from a game in another language, and no dump made on Windows, has been tried.** So it is a likely cause, not a proven one.

Other possible causes: all the Pokémon are in the Account Box, which the game leaves out; Possessed Pokémon wasn't ticked; or a dump made on Windows is laid out differently, for example `data\monsters.json` with a backslash.

## What to do

1. **Set up.** Python 3.12 (3.9 or newer works). The app itself needs no packages. If PowerShell shows odd characters, set `$env:PYTHONIOENCODING = "utf-8"`.
2. **Run the tests:** `python -m unittest discover tests`. Look into anything that fails only on Windows.
3. **Try a real Windows dump.** Ask the user to make one: in PokeMMO, Settings, Utilities, Dump Moddable Resources, Run Utility, tick only Possessed Pokémon, Yes. It lands in `dump\resources\dump.zip` inside PokeMMO's folder. Then, with the path filled in:
   ```
   python -c "import sys; from app import export; from app.reference import Reference; r = export.read(sys.argv[1], Reference()); print(len(r['found']), 'read,', len(r['skipped']), 'skipped', r['skipped'][:10])" "C:\path\to\dump.zip"
   ```
   Also list the names inside the zip, and the top-level parts of `data/monsters.json` with how many Pokémon each has.
4. **Try another language.** Ask the user to switch the game to another language, make a new dump, and run the same check. Everything should be read, with the same species, natures, abilities and moves as in English. The names may come from the ROM's language instead of the game's setting, so say which of the two you changed.
5. **See the bug in the released version.** `git worktree add ../breeder-1.3.0 v1.3.0`, then run step 3's check there on both dumps. If 1.3.0 reads the foreign dump fine, language was not the cause: say so and keep looking.
6. **Try the app:** `python -m app.server`. Import the dump through the window, both found by itself and dropped in by hand. Then check what is new in 2.0: with the app open, run the utility in the game again, and the list should update by itself (`app/sync.py`). Look at the Raids tab too. The floating button over the game exists only on the Mac (`packaging/mac/Breeder.swift`), so don't expect it here.
7. **Build the installer** if the steps above work. See "Build the app" in `README.md` and the `windows` job in `.github/workflows/build.yml`. It needs the .NET SDK and Inno Setup, so ask before installing them.
8. **Report** what you tried, what you saw, and what you could not check. Say plainly whether the player's problem was reproduced.

## Rules

- This repository is public. Never commit a `dump.zip`, a `.db` file, ROMs, anyone's email or name, or character names. Keep dumps outside this folder.
- Never automate, click in, type in or change the game. PokeMMO's rules forbid it. The user does everything in the game. The app only reads the file the game made.
- Running from the code keeps its list in `data\my-pokemon.db`. The installed app's list is in `%APPDATA%\PokeMMO Breeder`. Don't change or delete that one.
- Commit fixes to a new branch from `v2`, and add a test for each. Ask before pushing. Don't push to `main` (that updates the website), don't push a `v*` tag (that publishes a release), and don't post or email anything, unless the user says so.
- Text the app shows needs a translation in every file in `web/lang/`. `tests/test_languages.py` checks that.
- Write to the user in plain, simple words.
