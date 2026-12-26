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

**To add your Pokémon,** record your screen while you click through your PC boxes, then drop the video into the app. On Windows, Win + Alt + R starts and stops a recording. If the app says Windows can't read text yet, add English (United States) under Settings, Time & language, Language & region.

## What it does

- **My Pokémon:** one list per account. Import a screen recording of a PC box (arrow through each Pokémon at any pace; it tells you if one was skipped), import screenshots, or add by hand.
  Scanning isn't perfect, so check your list. Press **Edit** on any Pokémon to correct it. Anything the app isn't sure about is marked. Filter across all accounts by nature, IVs, gender, shiny, Alpha or unlocked Hidden Ability.
- **What can I breed?** The best IVs each family can reach with what you own. Each card is the cheapest way found, however many breeds it takes. Each row stands alone: breeding one uses up Pokémon another might need. Takes about 10 seconds after your list changes.
  Pick physical or special attackers (the attack they don't use is left out, Speed is always in), or raiders (30 or 31 in two stats plus a fitting nature). A fully grown Pokémon counts as an attacker if that base stat is 80 or more and within 10% of its other attack; Huge Power and Pure Power count double.
- **Alpha:** the same search using only Alphas, because an egg is an Alpha only if both parents are (Ditto too).
- **Plan a breed:** choose IVs, nature, ability and moves. Gives the breeds in order, items, trades between accounts, and what to buy.
- **Check a pair:** exact odds for one breed.

Your list is one file. Copy it to back it up:
- Mac: `~/Library/Application Support/PokeMMO Breeder/my-pokemon.db`
- Windows: `%APPDATA%\PokeMMO Breeder\my-pokemon.db`

It never touches the game: no login, no mods, nothing automated. It reads your recordings, and it reads (never changes) the Black or White file PokeMMO uses, to draw the Pokémon pictures on your own computer.

## How sure are the rules?

- From the game client's own text: 3 IVs pass and 3 average, Power items, Everstone, egg moves from either parent, hidden ability needs the main parent, Alpha needs both parents.
- From community guides: gender fees, 60% hidden ability chance, how the three passed IVs are picked.
- From the client's own data export (Settings, Utilities, Dump Moddable Resources): moves each Pokémon learns by level, TM, tutor and egg, and abilities. Checked against 9,596 moves on 2,528 real Pokémon, with none missing. An update to the game can change them.

The planner never returns a plan that breaks these rules, but it can occasionally miss a long one that exists.

## How accurate is scanning?

Tested on a Mac with recordings of six characters, 2,554 Pokémon. The first version got every detail right on 96.6% of them. Levels, natures, IVs and EVs were always right; the mistakes were moves, the Hidden Ability diamond, and three wrong shiny or Alpha marks. Those are fixed, but they were fixed using the same recordings, so other setups may still show some.

Windows uses a different text reader. Both get all 372 Pokémon in the sample recording right, but that recording was also used to fix them. Windows was only tested on that one recording, on GitHub's Windows computers, not on a home PC with PokeMMO.

The app also works out each Pokémon's stats from what it read and marks the IVs if they don't match the game's numbers.

## Code

`app/planner.py` search and odds · `app/overview.py` the What can I breed? search · `app/screenshot.py`, `app/recording.py`, `app/ocr.swift` (Mac), `app/windows/ocr.cs` (Windows) import · `app/store.py` database · `app/server.py` web server · `web/` interface · `tools/build_reference.py` rebuilds `data/reference.json` · `site/` the website, with a demo that runs the same planner in the browser (`tools/build_demo.py`)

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
