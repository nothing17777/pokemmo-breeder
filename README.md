# PokeMMO Breeder

See what you can breed from the Pokémon you already own, across all your PokeMMO characters. Pick a target and it gives you the cheapest plan it can find: which two to breed, in what order, what to hold, and what you still need to get.

## Install

Go to **Releases** on the right of this page and download the file for your computer.

| Computer | File |
|---|---|
| Mac with an Apple chip (M1 or newer) | `PokeMMO-Breeder-Mac-Apple-chip.dmg` |
| Mac with an Intel chip | `PokeMMO-Breeder-Mac-Intel.dmg` |
| Windows 10 or 11 | `PokeMMO-Breeder-Windows.exe` |

**Mac** (macOS 13 or newer): open the file and drag PokeMMO Breeder to Applications. The app isn't signed with a paid Apple account, so the first time your Mac refuses to open it. Go to System Settings, Privacy & Security, scroll down and press **Open Anyway**.

**Windows:** open the file and press Install. If Windows shows a blue warning, press **More info**, then **Run anyway**. It's the same reason: the app isn't signed.

Nothing else to install. There's no account and nothing is uploaded: your list stays on your computer.

**To add your Pokémon:**

1. Move the ones in your Account Box into your normal PC boxes. The game leaves the Account Box out.
2. In PokeMMO open Settings, Utilities. Next to Dump Moddable Resources, press **Run Utility**.
3. Tick only **Possessed Pokémon** and press **Yes**.
4. In the app, go to My Pokémon, press **Import from game**. The app finds your Pokémon by itself. If you made the file earlier, press **Use these**.

If you have more than one character, import each one before you run the utility on the next, because the game replaces the file every time. The app keeps them all, each under its own account. Import again whenever you want your list up to date. It updates the Pokémon you already have instead of adding them twice.

It finds PokeMMO wherever it's installed. If it can't, leave the game open and try again, or open "Not working?" in the import window to add `dump.zip` yourself. **Open the folder** there shows you the file. To find it by hand:
- Mac: `~/Library/Application Support/com.pokeemu.macos/pokemmo-client-live/dump/resources` (in Finder, Cmd + Shift + G)
- Windows: right-click your PokeMMO shortcut, press Open file location, then open `dump`, then `resources`

## What it does

- **My Pokémon:** one list per account. Import the game's export or add by hand, and press **Edit** on any Pokémon to correct it. Filter across all accounts by type, raid level, nature, IVs, moves, gender, shiny, Alpha, unlocked Hidden Ability and more. The export also gives each one's OT, so you can filter for your own (6★ raids want four).
- **What can I breed?** The best IVs each family can reach with what you own. Each card is the cheapest way found, however many breeds it takes. Each row stands alone: breeding one uses up Pokémon another might need. Takes about 10 seconds after your list changes.
  Pick physical or special attackers (the attack they don't use is left out, Speed is always in), or raiders (30 or 31 in two stats plus a fitting nature). A fully grown Pokémon counts as an attacker if that base stat is 80 or more and within 10% of its other attack; Huge Power and Pure Power count double.
- **Alpha:** the same search using only Alphas, because an egg is an Alpha only if both parents are (Ditto too).
- **Shiny:** which of your shinies can breed together, what to hold and the IVs to expect, and what to look for when one has no partner. **Plan a breed** also has a Shiny button that uses only shinies.
- **Plan a breed:** choose IVs, nature, ability and moves. Gives the breeds in order, items, trades between accounts, and what to buy.
- **Check a pair:** exact odds for one breed.

Your list is one file. Copy it to back it up:
- Mac: `~/Library/Application Support/PokeMMO Breeder/my-pokemon.db`
- Windows: `%APPDATA%\PokeMMO Breeder\my-pokemon.db`

It never touches the game: no login, no mods, nothing automated. To find PokeMMO it looks at the names of running programs, shortcuts and folders. It only reads two files in PokeMMO's own folder, and never changes them: the export you made, and the Black or White file, to draw the Pokémon pictures on your own computer.

## How sure are the rules?

- From the game client's own text: 3 IVs pass and 3 average, Power items, Everstone, egg moves from either parent, hidden ability needs the main parent, Alpha needs both parents.
- From community guides: gender fees, 60% hidden ability chance, how the three passed IVs are picked.
- From the client's own data export (Settings, Utilities, Dump Moddable Resources): moves each Pokémon learns by level, TM, tutor and egg, and abilities. Checked against 9,596 moves on 2,528 real Pokémon, with none missing. An update to the game can change them.

The planner never returns a plan that breaks these rules, but it can occasionally miss a long one that exists.

## Version 1.0: the video scanner

Version 1.0 read your Pokémon from a screen recording of your PC boxes. It got every detail right on 96.6% of 2,554 Pokémon the first time. The game's export is exact, so the scanner is no longer in the app. Its code is still here (`SCANNER` in `web/app.js` turns it back on).

## Code

`app/planner.py` search and odds · `app/overview.py` the What can I breed? search · `app/screenshot.py`, `app/recording.py`, `app/ocr.swift` (Mac), `app/windows/ocr.cs` (Windows) import from recordings · `app/export.py` import from the game's export · `app/game.py` finds PokeMMO · `app/store.py` database · `app/server.py` web server · `web/` interface · `tools/build_reference.py` rebuilds `data/reference.json` · `site/` the website, with a demo that runs the same planner in the browser (`tools/build_demo.py`)

**Run it from the code:** `python3 -m app.server` (Python 3.9 or newer, nothing to pip install). Importing also needs Apple's command line tools on a Mac, or `dotnet build app/windows/ocr.csproj -c Release -o build/reader` on Windows. Your list is then in `data/my-pokemon.db`.

**Build the app:** `pip install -r packaging/requirements.txt`, then `packaging/mac/build.sh 1.0.0` on a Mac or, on Windows, the `dotnet build` line above and `python -m PyInstaller packaging/breeder.spec`, then `iscc packaging\windows.iss` ([Inno Setup](https://jrsoftware.org/isinfo.php)) for the installer. Pushing a tag like `v1.0.0` makes GitHub build every version and publish them.

Tests: `python3 -m unittest discover tests` (set `SEED=n` for other random boxes)

## Raid Pokémon

Speed and one attack at 30 or 31, with a nature that raises either of those two and lowers neither (`raid()` in `app/reference.py`). These are never used up unless you tick "Allow using up my raid and EV-trained Pokémon". Edit a Pokémon and tick "OK to breed away" to exempt just that one.

EV-trained Pokémon (400 or more EVs in total) are protected the same way and share both switches.

"30 or 31" both count: the two raider buttons ask for 30 or better, with whichever of these natures is cheapest. 5×31 has a button each for Jolly, Adamant, Timid and Modest. Raiders take Adamant, Jolly, Lonely or Naughty for physical, Modest, Timid, Mild or Rash for special. Raiders you own with Hasty or Naive are still protected. If you see it differently, edit the Pokémon and set Raids yourself: raid ready as physical, special or support, or not for raids. Your choice always wins.

## How cheap a plan is

`_search()` in `app/planner.py` also works out a cost no plan can go below, so each plan says how far above it could be. Cost means items, gender fees and a value for every Pokémon used up (more for 31s, high levels and hidden abilities). Everstones are used up too and count as $5,000 until you set your price. Only guaranteed steps are planned, never gambles.

## Pictures

The app makes them on first start from the player's own Pokémon Black or White file. From the code, run `python3 -m app.pictures`. It works without them. They belong to Nintendo, so the picture files aren't part of the download or this repository. The videos and screenshots here do show them.

## Shared Account Box

Characters on one game login share an Account Box. Set it under My Pokémon, Edit account: plans then say what can go through the box and what needs a trade.

## Where PokeMMO's breeding rules differ

- Nidorina and Nidoqueen can breed: https://forums.pokemmo.com/index.php?/topic/36740-implemented-change-nidorina-and-nidoqueens-egg-group-to-field/
- Genderless Pokémon breed within their own family as well as with Ditto: https://pokemmo.shoutwiki.com/wiki/Beldum
- Shinies only breed with shinies: https://pokemmo.shoutwiki.com/wiki/Breeding
- Everstones are used up along with the parents: https://forums.pokemmo.com/index.php?/topic/49440-the-breeding-guide/
- A Nidoran♀ or Nidorina mother hatches Nidoran♀ or Nidoran♂ at random, so plans for Nidoran♂ use Ditto (the same is assumed for Illumise and Volbeat): https://pokemmo.shoutwiki.com/wiki/Nidorina
- Babies have to evolve before they can breed; legendaries, Unown and Shedinja never can.
- Starters and gifts can't be bred or traded. They have 15 in every IV, which is how the app spots them (`gift()` in `app/reference.py`).
- Shiny pairs pass 4 IVs (2 always from the better parent) and average 2: https://pokemmo.shoutwiki.com/wiki/Breeding
- Not settled: the hidden ability chance. Players say about 60%, one older guide says always when both parents have it.

## Credits

A fan project, not connected to PokeMMO, Nintendo, Game Freak or The Pokémon Company. Move, stat and evolution data comes from [PokeAPI](https://github.com/PokeAPI/pokeapi) (BSD-3-Clause).
