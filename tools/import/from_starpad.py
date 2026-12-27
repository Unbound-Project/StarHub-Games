"""Moves one of StarPad's games here: its list, title IDs, icon and pictures. Only needed until all have moved.

    python tools/import/from_starpad.py <StarPad's folder> <game folder name> [--meta <the game's meta folder>]

The banner comes from the meta folder, and so does the icon if StarPad has none.
"""
import argparse
import os
import shutil
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import make_3ds_images
import repo
import writing


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('starpad')
    parser.add_argument('folder')
    parser.add_argument('--meta')
    args = parser.parse_args()
    source = os.path.join(args.starpad, 'games', args.folder)
    target = os.path.join(repo.GAMES, args.folder)
    if os.path.exists(target):
        sys.exit('%s is already here.' % args.folder)
    titles = repo.read_jsonc(os.path.join(args.starpad, 'titles', 'supported_titles.jsonc'))['games']
    title = next(t for t in titles if t.get('folder') == args.folder)
    old = repo.read_jsonc(os.path.join(source, 'achievements.jsonc'))
    with open(os.path.join(source, 'achievements.jsonc'), encoding='utf-8') as file:
        comments = []
        for line in file:
            if not line.startswith('//'):
                break
            comments.append(line[2:].strip('\n').removeprefix(' ').replace(', built into the Achievement Centre', ''))

    os.makedirs(os.path.join(target, 'achievements'))
    owners, achievements = {}, []
    for a in old['achievements']:
        new = {k: a[k] for k in ('id', 'gameIndex', 'tier', 'name', 'description') if k in a}
        image = os.path.join(source, a['image']) if 'image' in a else None
        if image in owners:
            new['picture'] = owners[image]
        elif image and os.path.exists(image):
            owners[image] = a['id']
            path = os.path.join(target, 'achievements', a['id'] + '_wiiu.png')
            with Image.open(image) as picture:
                if picture.size == repo.PICTURE['wiiu']:
                    shutil.copyfile(image, path)
                else:
                    make_3ds_images.shrink(image, repo.PICTURE['wiiu']).save(path, optimize=True)
        achievements.append(new)
    writing.write_game(target, title['name'], {'wiiu': title['releases']})
    writing.write_achievements(target, comments, achievements, {k: old[k] for k in repo.STARPAD_ONLY if k in old})
    meta = {f.lower(): os.path.join(args.meta, f) for f in os.listdir(args.meta)} if args.meta else {}
    icon = os.path.join(source, 'icon.tga')
    if not os.path.exists(icon):
        icon = meta.get('icontex.tga')
    if icon:
        Image.open(icon).save(os.path.join(target, 'icon_wiiu.png'), optimize=True)
    if 'boottvtex.tga' in meta:
        Image.open(meta['boottvtex.tga']).convert('RGB').save(os.path.join(target, 'banner_wiiu.png'), optimize=True)
    made = make_3ds_images.make(repo.Game(target))
    print('%s: %d achievements, %d pictures, %d made for 3DS' % (args.folder, len(achievements), len(owners), len(made)))


if __name__ == '__main__':
    main()
