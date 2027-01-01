# StarHub Games

The games, achievement lists and artwork that StarPad (Wii U), the 3DS Achievements app and StarHub share. One folder
per game, and nothing here is code you need to understand to add one.

```
games/
  ResidentEvilRevelations/
    game.jsonc              its name, and its title IDs on each console
    achievements.jsonc      one list for both consoles
    conditions_3ds.txt      3DS only: what unlocks each achievement
    icon_wiiu.png           icon_3ds.png
    banner_wiiu.png         banner_3ds.png
    achievements/
      REREV_01_wiiu.png     REREV_01_3ds.png
template/                   copy this to add a game
tools/                      checks the folders and makes each app's files
```

`_wiiu` and `_3ds` say which console **shows** a picture, not which one the game is for. Both apps show each other's
games, so every picture is here at both sizes.

To add or fix a game, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Games on both consoles

They have one folder, one list and one progress. An achievement has the same ID on both, so unlocking it on either
counts once. One that only exists on a single console says so with `"platforms"`.

## Building

```
pip install -r requirements.txt
python tools/check.py       every mistake, and every picture still needed
python tools/build.py       makes out/: StarPad's, the 3DS app's and StarHub's files, and an index of them
python -m unittest discover -s tests
```

GitHub runs the check, the build and the tests on every change, and sends the finished files to two branches: `wiiu`
for StarPad and `3ds` for the 3DS app.

`games/` is what people edit. `out/` is made from it, and is never edited or committed:

```
games/MarioKart7/   becomes   out/3ds/achievements/games/0004000000030800/    the game (USA)
                              out/3ds/achievements/games/0004000000030700/    Europe, points to USA
                              out/3ds/achievements/games/0004000000030600/    Japan, points to USA
```

## The 3DS app's folders

The 3DS app opens a game's folder by its title ID, so `out/3ds` is laid out that way. The names in `games/` never reach a
3DS.

The app downloads its games from the `3ds` branch, which holds only the finished files, in
`achievements/games/<TitleID>/`. GitHub remakes the branch after every change to `main` that passes the check, so nothing
has to be converted on a 3DS and nobody has to run anything.

- **A change merged into `main` reaches 3DS players straight away.** To undo one, revert it on `main`.
- Never edit the `3ds` branch. The next change to `main` replaces it.
- The branch always has a single commit, so old pictures don't make the repository bigger.
- The app has this repository's owner and name, and the branch's name, built in. Don't change them once it is released.
- Wii U games go to `achievements/games/wiiu/<TitleID>/`, without their conditions: the 3DS app shows them with what
  StarHub says the player unlocked on a Wii U. A game on both consoles has a folder for each.

## StarPad's download

StarPad comes without any games. It downloads them from the `wiiu` branch the first time it starts, then checks the
branch each time it opens and downloads only the games that changed. `index.txt` lists the files and their checksums;
`files/` has one `.starpack` per game, holding its list, icon and pictures.

- **A change merged into `main` reaches Wii U players the next time they open StarPad.**
- Never edit the `wiiu` branch, rename it, or rename the repository: the address is built into StarPad.
- 3DS games are sent too, from StarPad release 9 on: older ones can't show them and never download them. One without
  `_wiiu` pictures is shown with its `_3ds` ones.
- Banners aren't sent: StarPad doesn't show them.
- `game.jsonc` can have two more entries in `"wiiu"`. `"needsRelease": 9` keeps a game from StarPad releases older than 9,
  whose plugin can't unlock it yet. `"pluginName"` is the plugin's name for the game, if it differs from this one.

A Wii U game also needs support in the Wii U plugin before anything in it can be unlocked. A 3DS game doesn't need any
code: its `conditions_3ds.txt` is enough.

## Credits

The lists, conditions and pictures of Mario Kart 7, New Super Mario Bros. 2 and Ocarina of Time 3D are from the
[3DS Achievements app](https://github.com/LiamTrader43/3ds-Achievements). The app is GPL-3.0, but its authors share the
lists and conditions they wrote here under MIT. Ocarina of Time 3D's names, descriptions and points come from the
community's [RetroAchievements set](https://retroachievements.org/game/10113) for the original game.

Mario Party 10's names and descriptions are from the
[Super Mario Wiki](https://www.mariowiki.com/List_of_Mario_Party_10_challenges) (CC BY-SA 4.0). Where the others came
from is at the top of each `achievements.jsonc`.

## Licence

The tools, and the lists and conditions written for this repository, are under the [MIT licence](LICENSE). It doesn't
cover:

- Game artwork, names and text, which belong to each game's publisher.
- Mario Party 10's names and descriptions, which stay under CC BY-SA 4.0.
- Ocarina of Time 3D's names, descriptions and points, which belong to their RetroAchievements authors.

Anything you contribute is shared under the same licence. Only add lists and pictures you are allowed to share.
