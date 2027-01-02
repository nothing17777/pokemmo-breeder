# What was found on Windows

Checked on 1 January 2027, on Windows 11 with Python 3.12.10, following `WINDOWS-PROMPT.md`. No code was changed.

## The player's problem: not reproduced

A player on Windows 10 is told there are no Pokémon in their `dump.zip`, in both the installed app and the browser version. Four real dumps were made on Windows, from one character with 334 Pokémon. Only the game's own language (Settings, Language) was changed between them. The ROM was the same English Pokémon Black each time.

| Game language | 1.3.0 | v2 |
|---|---|---|
| English | 334 read | 334 read |
| Simplified Chinese | 331 read, 3 skipped | 334 read |
| Spanish | 331 read, 3 skipped | 334 read |
| Brazilian Portuguese | 331 read, 3 skipped | 334 read |

In v2 all four give the same species, natures, abilities, moves, IVs and EVs.

- **Windows alone is not the cause.** The zip holds `info.xml` and `data/monsters.json`, with an ordinary slash. The app found PokeMMO and the dump by itself.
- **The game's language is not the cause.** Species and nature names stayed English in every dump. Only 3 Pokémon had a translated move name (1.3.0 skips those) and 2 or 3 a translated ability (1.3.0 leaves it empty). v2 fixes both.
- **The names probably come from the ROM.** A ROM in another language could make 1.3.0 skip everything, which would give exactly this message. **Not tested:** no such ROM was available.

1.3.0 says "There are no Pokémon in that file." both when the list is empty and when every Pokémon in it was skipped. "There's no list of your Pokémon in that file." is different: `data/monsters.json` is missing, most likely because Possessed Pokémon wasn't ticked.

### Next

1. Ask the player what language their ROM is, whether their Pokémon are in the PC or the Account Box, and what the message says word for word.
2. Run their dump through 1.3.0 and v2. Keep it out of this repository.
   - Only 1.3.0 fails: v2 already has the fix.
   - Both fail: the file shows the real cause.
   - Both work: look at how they import it.

## Also checked

- All 167 tests pass on Windows.
- Import works when the app finds the file itself, and with Choose file. Importing the same dump again adds nothing twice.
- The list updated by itself within seconds of a new dump. Nothing about the Pokémon had changed, so a real addition or change hasn't been seen on Windows.
- The Raids tab opens and matches Pokémon to raids.

## Found on the way: no Pokémon pictures on Windows (not fixed)

`find()` in `app/pictures.py` only looks in PokeMMO's `roms` folder. On this computer that folder is empty: PokeMMO uses the ROM from where the player picked it, and keeps the path in `config/main.properties` (here in `client.roms.nds2`, written like `C\:/Folder/Game.nds`). So no pictures are made and the app shows none.

A fix would read that path from `main.properties`, and only that file: `savedcredentials.properties` is in the same folder and must never be opened. The README says the app reads only two files, both in PokeMMO's own folder, so that text has to change too.

## Not checked

- Dragging `dump.zip` onto the window
- The installed app and building the installer
- Windows 10
- The browser version with these dumps
- A ROM in another language
