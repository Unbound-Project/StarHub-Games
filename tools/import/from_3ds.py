"""Moves one of the 3DS app's games here, taking its pictures out of its .bin and .smdh files. Only needed
until all have moved.

    python tools/import/from_3ds.py <the app's achievements/games folder> <TitleID> <game folder name> <region> <product code>

There is no tier in a definitions.txt, so points of 25 or more become gold, 10 or more silver and the rest bronze.
The app has no picture larger than 48x48, so the _wiiu ones are still needed afterwards. Pictures for locked
achievements come over too: one achievement_locked_3ds.png when every achievement has the same one, else one
achievements/<ID>_locked_3ds.png each.
"""
import os
import re
import struct
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import repo
import writing


REGIONS = {'USA': 'USA', 'EUR': 'EUR', 'Europe': 'EUR', 'JPN': 'JPN', 'Japan': 'JPN'}


def untiled565(data, size, transparent):
    image = Image.new('RGBA', (size, size))
    pixels, across = image.load(), size // 8
    for i, (value,) in enumerate(struct.iter_unpack('<H', data)):
        tile, inner = divmod(i, 64)
        x = tile % across * 8 + (inner & 1 | inner >> 1 & 2 | inner >> 2 & 4)
        y = tile // across * 8 + (inner >> 1 & 1 | inner >> 2 & 2 | inner >> 3 & 4)
        r, g, b = value >> 11, value >> 5 & 63, value & 31
        pixels[x, y] = (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2, 0 if transparent and not value else 255)
    return image


def tier_for(points):
    return 'gold' if points >= 25 else 'silver' if points >= 10 else 'bronze'


def read_definitions(text):
    """Returns (name, achievements, conditions text)."""
    name, achievements, kept = None, {}, []
    for line in text.splitlines():
        words = line.split()
        if not words or words[0].startswith('#'):
            kept.append(line)
        elif words[0] == '@title':
            name = line.split(None, 1)[1].strip()
            while kept and kept[-1].startswith('#'):        # the comment about the name
                kept.pop()
        elif words[0].startswith('@'):
            kept.append(line)
        else:
            size = 1 if words[1].startswith('rc:') or words[1] == '@parts' else 3
            fields = [f.strip() for f in line.split(None, size + 1)[size + 1].split('|')]
            points = int(fields[2]) if len(fields) > 2 else 10
            kept.append(' '.join(words[:size + 1]))
            if words[0] not in achievements:
                a = {'id': words[0], 'tier': tier_for(points), 'name': {'en': fields[0]}, 'description': {'en': fields[1]}}
                if points != repo.TIERS[a['tier']]:
                    a['points'] = points
                achievements[words[0]] = a
    return name, list(achievements.values()), re.sub(r'\n{3,}', '\n\n', '\n'.join(kept)).strip() + '\n'


def other_releases(root, main):
    for title in sorted(os.listdir(root)):
        path = os.path.join(root, title, 'version.txt')
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as file:
            text = file.read()
        if not re.search(r'^game\s+%s\s*$' % main, text, re.M):
            continue
        release = {'titleId': title}
        named = re.search(r'\((%s)(?:, (CTR-\S+?))?\)' % '|'.join(REGIONS), text)
        if named:
            release['region'] = REGIONS[named[1]]
            if named[2]:
                release['productCode'] = named[2]
        edition = re.match(r'# .*?(\w+ Edition) \(', text)
        if edition:
            release['notes'] = edition[1]
        shifts = [' '.join(s.split()) for s in re.findall(r'^shift ([^#\n]+)', text, re.M)]
        if shifts:
            release['shifts'] = shifts
        yield release


def main():
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    root, title, folder, region, code = sys.argv[1:]
    source, target = os.path.join(root, title), os.path.join(repo.GAMES, folder)
    if os.path.exists(target):
        sys.exit('%s is already here.' % folder)

    def read(name):
        with open(os.path.join(source, name), 'rb') as file:
            return file.read()

    name, achievements, conditions = read_definitions(read('definitions.txt').decode('utf-8'))
    os.makedirs(os.path.join(target, 'achievements'))
    releases = [{'titleId': title, 'region': region, 'productCode': code}, *other_releases(root, title)]
    writing.write_game(target, name, {'3ds': releases})
    writing.write_achievements(target, ['%s (3DS) achievements, from the 3DS Achievements app:' % name,
                                        'https://github.com/LiamTrader43/3ds-Achievements'], achievements)
    writing.write_text(os.path.join(target, repo.CONDITIONS), conditions)
    icons = read('icons.bin')
    count, locked = struct.unpack_from('<H', icons, 6)[0], {}
    for i in range(count):
        id_, at, locked_at = struct.unpack_from('<32sII', icons, 8 + 40 * i)
        id_ = id_.rstrip(b'\0').decode()
        picture = untiled565(icons[at:at + 4608], 48, True)
        picture.save(os.path.join(target, 'achievements', id_ + '_3ds.png'), optimize=True)
        if locked_at:
            locked[id_] = icons[locked_at:locked_at + 4608]
    if locked and len(locked) == count and len(set(locked.values())) == 1:
        untiled565(next(iter(locked.values())), 48, True).save(os.path.join(target, repo.LOCKED), optimize=True)
    else:
        for id_, data in locked.items():
            untiled565(data, 48, True).save(os.path.join(target, 'achievements', id_ + '_locked_3ds.png'),
                                            optimize=True)
    untiled565(read('title.smdh')[0x24C0:], 48, False).convert('RGB').save(
        os.path.join(target, 'icon_3ds.png'), optimize=True)
    b, g, r = Image.frombytes('RGB', (240, 432), read('hero.bin')).split()
    Image.merge('RGB', (r, g, b)).transpose(Image.ROTATE_90).save(os.path.join(target, 'banner_3ds.png'), optimize=True)
    if os.path.exists(os.path.join(source, 'trophy.bin')):
        trophy = read('trophy.bin')
        for name_, at in ((repo.TROPHY, 0), (repo.TROPHY_LOCKED, 4608)):
            untiled565(trophy[at:at + 4608], 48, False).convert('RGB').save(os.path.join(target, name_), optimize=True)
    print('%s: %d achievements' % (folder, len(achievements)))


if __name__ == '__main__':
    main()
