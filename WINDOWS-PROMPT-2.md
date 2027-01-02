# Second prompt for Claude on the Windows computer

Run `git fetch --tags`, then read `WINDOWS-FINDINGS.md` on the `origin/windows-findings` branch. A player on Windows is still told there are no Pokémon in their dump.zip, in both the installed app and the browser version. Find out which mistakes or situations give that message. Change no code yet.

Needs version 1.3.1. If it isn't on the [Releases page](https://github.com/nothing17777/pokemmo-breeder/releases) yet, tell the user and wait for it before the import checks.

Ask me to make each of these dumps in PokeMMO, one at a time. Copy each to a folder outside the repo before I make the next, because the game replaces the file:

1. Only Possessed Pokémon ticked, on a character whose PC and party are as empty as I can safely make them, with Pokémon in the Account Box.
2. Possessed Pokémon not ticked, but something else ticked.
3. Everything ticked.
4. Made at the login or character screen, if the game allows it.
5. Made right after logging in, before opening the PC.

For each one, list the files in the zip, the parts of `data/monsters.json` and how many Pokémon each has. Then import it into the installed 1.3.1 app (from the GitHub release) and into https://nothing17777.github.io/pokemmo-breeder/demo/?mine, and write down the exact message from each.

Also check:

- Dragging dump.zip onto the import window.
- Choosing the wrong zip, such as PokeMMO's own `data\resources.zip`.
- An old dump.zip being picked up instead of the new one, for example with two PokeMMO folders on the computer.
- Whether the Pokémon pictures show in the installed 1.3.1 app.

Don't download any ROMs, and never click or type in the game yourself. This repo is public, so never commit dumps, character names or anyone's email. Add what you find to `WINDOWS-FINDINGS.md` on the `windows-findings` branch, and ask me before pushing.
