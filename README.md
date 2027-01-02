# PokeMMO Breeder

**[▶ Use it in your browser](https://nothing17777.github.io/pokemmo-breeder/demo/?mine)** with your own Pokémon, nothing to install  |  **[Demo](https://nothing17777.github.io/pokemmo-breeder/demo/)** with mine  |  **[Website](https://nothing17777.github.io/pokemmo-breeder/)**  |  **[Watch the short video](https://nothing17777.github.io/pokemmo-breeder/tour.mp4)**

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

It runs fine on an ordinary computer. With 2,556 Pokémon the app itself used about 120 MB of memory, and up to about 290 MB for the few seconds a full search takes (measured on a Mac; the window adds some more). 8 GB of RAM should be plenty.

Nothing else to install. There's no account and nothing is uploaded: your list stays on your computer. Once a day the installed app asks GitHub for the newest version's number, so it can tell you when there's an update. **Update now** downloads it from GitHub, checks it, and opens the new version, with your list kept.

**To add your Pokémon:**

1. Move the ones in your Account Box into your normal PC boxes. The game leaves the Account Box out.
2. In PokeMMO open Settings, Utilities. Next to Dump Moddable Resources, press **Run Utility**.
3. Tick only **Possessed Pokémon** and press **Yes**.
4. In the app, go to My Pokémon, press **Import from game**. The app finds your Pokémon by itself. If you made the file earlier, press **Use these**.

If you have more than one character, import each one before you run the utility on the next, because the game replaces the file every time. The app keeps them all, each under its own account. After that, the installed app keeps the list up to date by itself: leave it open, run the utility again, and it reads the new file, works out which character it's from (or asks if it isn't sure) and shows what hatched, evolved, arrived or is gone. You can undo the newest update. In the browser version, import again yourself. Either way it updates the Pokémon you already have instead of adding them twice.

It finds PokeMMO wherever it's installed. If it can't, leave the game open and try again, or open "Not working?" in the import window to add `dump.zip` yourself. **Open the folder** there shows you the file. To find it by hand:
- Mac: `~/Library/Application Support/com.pokeemu.macos/pokemmo-client-live/dump/resources` (in Finder, Cmd + Shift + G)
- Windows: right-click your PokeMMO shortcut, press Open file location, then open `dump`, then `resources`

## What it does

- **My Pokémon:** one list per account. Import the game's export or add by hand, and press **Edit** on any Pokémon to correct it. Filter across all accounts by type, raid level, nature, IVs, moves, gender, shiny, Alpha, unlocked Hidden Ability and more. The export also gives each one's OT, so you can pick one character and see every Pokémon with its OT, whichever account holds it (some raids require your own OT).
- **What can I breed?** The best IVs each family can reach with what you own. Each card is the cheapest way found, however many breeds it takes. Each row stands alone: breeding one uses up Pokémon another might need. Takes about 10 seconds after your list changes.
  Pick physical or special attackers (the attack they don't use is left out, Speed is always in), or raiders (30 or 31 in two stats plus a fitting nature). A fully grown Pokémon counts as an attacker if that base stat is 80 or more and within 10% of its other attack; Huge Power and Pure Power count double.
- **Alpha:** the same search using only Alphas, because an egg is an Alpha only if both parents are (Ditto too).
- **Costume:** the same search for your Pokémon with an event costume. One parent in every step wears it, so the baby keeps it. Everywhere else they're left alone, so you never breed a costume away by accident.
- **Shiny, Hunt a new shiny:** pick a Pokémon and see about how many eggs your boxes can make, which pairs to start with, the chance so far, and how many Dittos, how much money and how many hours a goal takes. It counts your eggs too.
- **Shiny, Breed my shinies:** which of your shinies can breed together, what to hold and the IVs to expect, and what to look for when one has no partner. **Plan a breed** also has a Shiny button that uses only shinies.
- **Raids (experimental):** guides for raid bosses, matched to your own Pokémon, and which of them need the least training to be ready.
- **On the Mac, a button over the game:** a small round button on top of PokeMMO opens the app, and so does Control + Option + B. It's the app's own window: it only asks the system which app is in front and where its window is, and nothing is read from, clicked or typed in the game.
- **Plan a breed:** pick a family by its lowest form, the one that hatches (searching Hydreigon finds Deino). Choose IVs, nature, ability and moves. Gives the breeds in order, items, trades between accounts, and what to buy.
- **Check a pair:** exact odds for one breed.
- **Seven languages:** English, Spanish, Brazilian Portuguese, French, German, Italian and Simplified Chinese, from the menu at the top. Claude (an AI) translated them, so some words may be wrong. If you spot one, please [open an issue](https://github.com/nothing17777/pokemmo-breeder/issues). The texts are in `web/lang/`.

Your list is one file. Copy it to back it up:
- Mac: `~/Library/Application Support/PokeMMO Breeder/my-pokemon.db`
- Windows: `%APPDATA%\PokeMMO Breeder\my-pokemon.db`

It never touches the game: no login, no mods, nothing automated. To find PokeMMO it looks at the names of running programs, shortcuts and folders. It only reads these files, and never changes them: the export you made; your Black or White file and PokeMMO's own item icons (`data/resources.zip`), to draw the pictures on your own computer; and, if the Black or White file isn't in PokeMMO's folder, its settings (`config/main.properties`), only to see where that file is. It never opens the file with your saved login.

## How sure are the rules?

- From the game client's own text: 3 IVs pass and 3 average, Power items, Everstone, egg moves from either parent, Alpha needs both parents, shiny pairs, and that the daycare only charges for choosing a gender.
- From community guides: gender fees ($5,000, $10,000 or $25,000; one old wiki says $9,000 for the middle one), how the three passed IVs are picked, the shiny odds.
- From the developers' changelogs, all 91 back to 2013 checked on 26 December 2026: three IVs pass and three average, Everstones and Power items are used up and always work, no two of the same Power item, shiny IVs, whose OT the baby gets, genderless families, hidden abilities, Alphas, and gender deciding between Nidoran♀ and ♂.
- From the client's own data export (Settings, Utilities, Dump Moddable Resources): moves each Pokémon learns by level, TM, tutor and egg, and abilities. All 649 species were compared with it on 26 December 2026: base stats, types, gender odds, egg groups and abilities all match. Checked against 9,596 moves on 2,528 real Pokémon, with none missing. An update to the game can change them.

The planner never returns a plan that breaks these rules, but it can occasionally miss a long one that exists.

## Version 1.0: the video scanner

Version 1.0 read your Pokémon from a screen recording of your PC boxes. It got every detail right on 96.6% of 2,554 Pokémon the first time. The game's export is exact, so the scanner is no longer in the app. Its code is still here (`SCANNER` in `web/app.js` turns it back on).

## Code

`app/planner.py` search and odds · `app/overview.py` the What can I breed? search · `app/screenshot.py`, `app/recording.py`, `app/ocr.swift` (Mac), `app/windows/ocr.cs` (Windows) import from recordings · `app/export.py` import from the game's export · `app/game.py` finds PokeMMO · `app/shiny.py` and `app/hunt.py` the Shiny tab · `app/store.py` database · `app/server.py` web server · `web/` interface · `tools/build_reference.py` rebuilds `data/reference.json` · `web/lang/` translations (`tools/build_languages.py` makes the name lists) · `site/` the website, with a demo that runs the same planner in the browser (`tools/build_demo.py`)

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
- Everstones are used up along with the parents: https://forums.pokemmo.com/index.php?/topic/49811-x/
- Nidoran♀ and Nidoran♂ hatch from the same parents, and so do Illumise and Volbeat. The gender chosen at the daycare decides which, so plans always choose one: https://forums.pokemmo.com/index.php?/topic/112568-x/
- Babies have to evolve before they can breed; legendaries, Unown and Shedinja never can.
- Starters and gifts can't be bred or traded. They have 15 in every IV, which is how the app spots them (`gift()` in `app/reference.py`).
- Shiny pairs pass 4 IVs (2 always from the better parent) and average 2: https://pokemmo.shoutwiki.com/wiki/Breeding
- Shiny eggs from normal parents: 1 in 30,000, and bonuses multiply (Donator and a +10% charm make 1 in 24,300). It's decided when you get the egg, each egg uses a Poké Ball, and events don't count: https://forums.pokemmo.com/index.php?/topic/120706-pokemmo-shiny-hunting-guide-2026-encnespt-released-in-2020/
- The baby inherits the hidden ability of either parent, if that parent is of the baby's own family: https://forums.pokemmo.com/index.php?/topic/147215-x/ (notes at the end). Some calculators say 60%, which is the rule in the original games; no PokeMMO source for it was found.
- Not settled: the exact gender fees. $25,000 for the rarest is on the wiki (edited October 2026), one planner says $21,000.

## Credits

A fan project, not connected to PokeMMO, Nintendo, Game Freak or The Pokémon Company. Move, stat and evolution data comes from [PokeAPI](https://github.com/PokeAPI/pokeapi) (BSD-3-Clause).
