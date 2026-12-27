"""Makes the _3ds pictures from the _wiiu ones.

    python tools/make_3ds_images.py [--redo] [game folder name ...]

Only makes the ones that aren't there yet, so a _3ds picture drawn by hand is kept. --redo makes them all again.
Nothing is made the other way round: a 48x48 picture enlarged for a TV looks blurred.
"""
import argparse
import os

from PIL import Image, ImageOps

import repo


def shrink(source, size):
    """The picture cut from its middle to the size's shape, then made that size."""
    with Image.open(source) as image:
        image = image.convert('RGBA')
        opaque = image.getchannel('A').getextrema() == (255, 255)
        # Scaled with its colours multiplied by its transparency, so the edges get no dark or light fringe.
        image = ImageOps.fit(image.convert('RGBa'), size, Image.LANCZOS).convert('RGBA')
    return image.convert('RGB') if opaque else image


def make(game, redo=False):
    """Returns the files it made."""
    wanted = [(game.icon('wiiu'), game.icon('3ds'), repo.ICON['3ds']),
              (game.banner('wiiu'), game.banner('3ds'), repo.BANNER['3ds'])]
    for a in game.achievements:
        wanted.append((game.picture(a, 'wiiu'), game.picture(a, '3ds'), repo.PICTURE['3ds']))
    made = []
    for source, target, size in dict.fromkeys(wanted):
        if os.path.exists(source) and (redo or not os.path.exists(target)):
            shrink(source, size).save(target, optimize=True)
            made.append(target)
    return made


def main():
    parser = argparse.ArgumentParser(description='Makes the _3ds pictures from the _wiiu ones.')
    parser.add_argument('--redo', action='store_true', help='make them all again, hand-drawn ones included')
    parser.add_argument('games', nargs='*')
    args = parser.parse_args()
    for path in repo.game_folders():
        if not args.games or os.path.basename(path) in args.games:
            print('%s: %d made' % (os.path.basename(path), len(make(repo.Game(path), args.redo))))


if __name__ == '__main__':
    main()
