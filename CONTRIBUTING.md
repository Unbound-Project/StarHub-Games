# Adding a game

1. Copy `template/MyGame` into `games/` and name it after the game, letters and digits only: `games/MarioKart7`.
2. Fill in `game.jsonc` and `achievements.jsonc`. The comments in them explain each part. The files are JSON, with
   `//` comments allowed.
   A new Wii U game also needs a new plugin: put the first StarPad release that has it in `"needsRelease"`, inside
   `"wiiu"` in `game.jsonc`.
3. For a 3DS game, write `conditions_3ds.txt`. Delete it for a Wii U one.
4. Add the pictures below.
5. Run `python tools/make_3ds_images.py MyGame`, then `python tools/check.py MyGame`. If you can't run them, open the
   pull request anyway: GitHub runs the check and lists what is wrong or missing.

## Pictures

All PNG, at exactly these sizes:

| Picture | File | `_wiiu` | `_3ds` |
|---|---|---|---|
| Game icon | `icon_wiiu.png`, `icon_3ds.png` | 128x128 | 48x48 |
| Banner | `banner_wiiu.png`, `banner_3ds.png` | 1280x720 | 432x240 |
| Each achievement | `achievements/<ID>_wiiu.png`, `achievements/<ID>_3ds.png` | 128x128 | 48x48 |

- You only need the `_wiiu` ones. `make_3ds_images.py` makes the rest, and leaves alone any `_3ds` picture that is
  already there, so you can draw your own where small text can't be read.
- Don't enlarge a `_3ds` picture into a `_wiiu` one. It looks blurred on a TV. Leave it out and someone may have a
  better one.
- Keep a banner's logo about 50 pixels away from the left and right edges: the 3DS cuts them off.
- The Wii U's own icon and banner are in a game's `meta` folder: `iconTex.tga` and `bootTvTex.tga`, already the right
  sizes. Save them as PNG.
- Missing pictures don't stop a game from going in.
- 3DS games can also have `trophy_3ds.png` and `trophy_locked_3ds.png` (48x48). The 3DS app shows them for an achievement
  that has no picture of its own. Without the locked one, it is made from the other.
- A locked achievement shows its own picture in grey in the 3DS app. To show something else, add
  `achievement_locked_3ds.png` (48x48) for every achievement in the game, or `achievements/<ID>_locked_3ds.png` for one.
  One for a single achievement wins over the game's.

## A game on both consoles

Use one folder, with both consoles in `game.jsonc`.

- Give an achievement one entry only if it means the same thing on both. If one version asks for 50 wins and the other
  for 100, make two.
- An achievement only one version has gets `"platforms": ["wiiu"]` or `["3ds"]`.
- A sequel, or a version sold as its own game with other content, gets its own folder.

## Never change an ID

Players' unlocks are saved under achievement IDs, so renaming one loses them. Names, descriptions, tiers and pictures
can be changed at any time.
