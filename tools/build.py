"""Makes each app's files from the game folders.

    python tools/build.py [--out folder]

    out/wiiu/games/<Folder>/       StarPad: achievements.jsonc, icon.tga, banner.png, images/
    out/wiiu/supported_titles.jsonc
    out/3ds/achievements/games/<TitleID>/
                                   the 3DS app, laid out as its own repository is: definitions.txt, icons.bin,
                                   hero.bin, title.smdh, trophy.bin, and version.txt for the other regions
    out/3ds/for_later/games/<TitleID>/
                                   pictures of the games that can't be earned on 3DS, for when the app can show them
    out/starhub/tiers.json         StarHub: what each achievement is worth
    out/index.json                 every file above with its size and SHA-256, for apps that download them
"""
import argparse
import hashlib
import json
import os
import shutil
import struct
import sys

from PIL import Image, ImageOps

import check
import repo

SMDH_LANGUAGES = 16
MOST_DEFINITIONS = 64 * 1024        # what the 3DS app reads


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as file:
        file.write(data.encode('utf-8') if isinstance(data, str) else data)


def one_line(value):
    return json.dumps(value, ensure_ascii=False)


# --- Wii U -----------------------------------------------------------------------------------------------------------

def tga(image):
    """A 32-bit TGA with its bottom row first, as the Wii U's own iconTex.tga."""
    header = struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, image.width, image.height, 32, 8)
    return header + image.convert('RGBA').transpose(Image.FLIP_TOP_BOTTOM).tobytes('raw', 'BGRA')


def build_wiiu(game, folder):
    top = {'version': 1}
    top.update((k, game.list[k]) for k in repo.STARPAD_ONLY if k in game.list)
    top['game'] = game.name
    rows = []
    for a in game.achievements:
        row = {k: a[k] for k in ('id', 'gameIndex', 'tier', 'name', 'description') if k in a}
        if os.path.exists(game.picture(a, 'wiiu')):
            row['image'] = 'images/%s.png' % game.picture_id(a)
            target = os.path.join(folder, 'images', game.picture_id(a) + '.png')
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(game.picture(a, 'wiiu'), target)
        rows.append(row)
    text = '{\n' + ''.join('    %s: %s,\n' % (one_line(k), one_line(v)) for k, v in top.items())
    text += '    "achievements": [\n' + ',\n'.join('        ' + one_line(r) for r in rows) + '\n    ]\n}\n'
    write(os.path.join(folder, 'achievements.jsonc'), text)
    if os.path.exists(game.icon('wiiu')):
        with Image.open(game.icon('wiiu')) as image:
            write(os.path.join(folder, 'icon.tga'), tga(image))
    if os.path.exists(game.banner('wiiu')):
        shutil.copyfile(game.banner('wiiu'), os.path.join(folder, 'banner.png'))


def supported_title(game):
    """The game's entry in StarPad's supported_titles.jsonc, with the consoles it can be earned on."""
    earned = [p for p in game.platforms() if game.earned_on(p)]
    releases = []
    for platform in earned:
        for release in game.releases(platform):
            releases.append({k: v for k, v in release.items() if k != 'shifts'})
    return {'name': game.name, 'folder': game.folder, 'platforms': earned, 'releases': releases}


# --- 3DS -------------------------------------------------------------------------------------------------------------

def tiled565(image, transparent=True):
    """RGB565 in 8x8 tiles with each tile's pixels in Z order. 0 is see-through, so black becomes the darkest grey."""
    image = image.convert('RGBA')
    pixels, across, out = image.load(), image.width // 8, bytearray()
    for i in range(image.width * image.height):
        tile, inner = divmod(i, 64)
        x = tile % across * 8 + (inner & 1 | inner >> 1 & 2 | inner >> 2 & 4)
        y = tile // across * 8 + (inner >> 1 & 1 | inner >> 2 & 2 | inner >> 3 & 4)
        r, g, b, a = pixels[x, y]
        value = r >> 3 << 11 | g >> 2 << 5 | b >> 3
        if transparent:
            value = 0 if a < 128 else value or 0x0821
        out += struct.pack('<H', value)
    return bytes(out)


def icons_bin(game):
    """The format is in the 3DS app's sysmodule/tracker/source/icons.h. Pictures used twice are stored once. A Wii U
    achievement whose ID is too long for it is left out, so the app shows that one without its picture."""
    entries = [a for a in game.achievements
               if len(a['id']) <= repo.LONGEST_3DS_ID and os.path.exists(game.picture(a, '3ds'))]
    index = bytearray(b'A3IC' + struct.pack('<HH', 1, len(entries)))
    body, places = bytearray(), {}
    for a in entries:
        source = game.picture(a, '3ds')
        if source not in places:
            places[source] = 8 + 40 * len(entries) + len(body)
            with Image.open(source) as image:
                body += tiled565(image)
        index += a['id'].encode('ascii').ljust(32, b'\0') + struct.pack('<II', places[source], 0)
    return bytes(index + body)


def hero_bin(image):
    """The banner as the 3DS screen's own memory has it: column by column, bottom row first, BGR."""
    r, g, b = image.convert('RGB').transpose(Image.ROTATE_270).split()
    return Image.merge('RGB', (b, g, r)).tobytes()


def trophy_bin(unlocked, locked=None):
    """The 3DS app's picture for achievements without their own, unlocked then locked, on its black background."""
    def flat(image):
        image = image.convert('RGBA')
        return Image.alpha_composite(Image.new('RGBA', image.size, (0, 0, 0, 255)), image).convert('RGB')

    unlocked = flat(unlocked)
    locked = flat(locked) if locked else ImageOps.grayscale(unlocked).point(lambda v: v * 45 // 100)
    return tiled565(unlocked, False) + tiled565(locked, False)


def title_smdh(name, icon):
    """The 3DS's own icon file: the name in every language, then the icon at both sizes."""
    def text(value, size):
        return value.encode('utf-16-le')[:size - 2].ljust(size, b'\0')

    title = text(name, 0x80) + text(name, 0x100) + text('', 0x80)
    # Ratings, every region allowed, no online IDs, shown in the HOME Menu.
    settings = struct.pack('<16xIIQIHHfI', 0x7FFFFFFF, 0, 0, 1, 0, 0, 0, 0)
    small = icon.convert('RGB').resize((24, 24), Image.LANCZOS)
    return (b'SMDH' + bytes(4) + title * SMDH_LANGUAGES + settings + bytes(8)
            + tiled565(small, False) + tiled565(icon, False))


def definitions(game):
    """The 3DS app's definitions.txt: the conditions with each achievement's name, description and points."""
    by_id = {a['id']: a for a in game.achievements}
    lines = ['@title ' + game.name]
    for kind, id_, rest in game.conditions.lines:
        if kind == 'condition':
            a = by_id[id_]
            rest = '%s %s %s | %s | %d' % (id_, rest, a['name']['en'], a['description']['en'], game.points(a))
        lines.append(rest)
    return '\n'.join(lines) + '\n'


def build_3ds(game, out):
    earned = bool(game.earned_on('3ds'))
    root = os.path.join(out, 'achievements' if earned else 'for_later', 'games')
    releases = game.releases('3ds') or game.releases('wiiu')
    main = releases[0]['titleId']
    folder = os.path.join(root, main)
    if earned:
        text = definitions(game)
        if len(text.encode('utf-8')) > MOST_DEFINITIONS:
            sys.exit('%s: definitions.txt is over the 3DS app\'s 64 KB' % game.folder)
        write(os.path.join(folder, 'definitions.txt'), text)
        for release in releases[1:]:
            which = ', '.join(release[k] for k in ('region', 'productCode') if k in release) or 'another release'
            shared = '%s game' % releases[0]['region'] if 'region' in releases[0] else 'main game'
            lines = ["# %s (%s): the %s's achievements and progress" % (game.name, which, shared), 'game ' + main]
            lines += ['shift ' + shift for shift in release.get('shifts', [])]
            write(os.path.join(root, release['titleId'], 'version.txt'), '\n'.join(lines) + '\n')
    if any(os.path.exists(game.picture(a, '3ds')) for a in game.achievements):
        write(os.path.join(folder, 'icons.bin'), icons_bin(game))
    if os.path.exists(game.banner('3ds')):
        with Image.open(game.banner('3ds')) as image:
            write(os.path.join(folder, 'hero.bin'), hero_bin(image))
    if os.path.exists(game.icon('3ds')):
        with Image.open(game.icon('3ds')) as image:
            write(os.path.join(folder, 'title.smdh'), title_smdh(game.name, image))
    if os.path.exists(game.file(repo.TROPHY)):
        with Image.open(game.file(repo.TROPHY)) as unlocked:
            if os.path.exists(game.file(repo.TROPHY_LOCKED)):
                with Image.open(game.file(repo.TROPHY_LOCKED)) as locked:
                    data = trophy_bin(unlocked, locked)
            else:
                data = trophy_bin(unlocked)
        write(os.path.join(folder, 'trophy.bin'), data)


# --- both ------------------------------------------------------------------------------------------------------------

def tier_table(games):
    table = {'version': 1}
    for platform in repo.PLATFORMS:
        table[platform] = {a['id']: a['tier'] for a in sorted(
            (a for g in games for a in g.earned_on(platform)), key=lambda a: a['id'])}
    return table


def index(games, out):
    files = {}
    for folder, _, names in os.walk(out):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, 'rb') as file:
                data = file.read()
            files[os.path.relpath(path, out).replace(os.sep, '/')] = [len(data), hashlib.sha256(data).hexdigest()]
    listed = [{'folder': g.folder, 'name': g.name, 'achievements': len(g.achievements),
               **{p: [r['titleId'] for r in g.releases(p)] for p in g.platforms()}} for g in games]
    return {'version': 1, 'games': listed, 'files': dict(sorted(files.items()))}


def build(games, out):
    if os.path.exists(out):
        if os.listdir(out) and not os.path.exists(os.path.join(out, 'index.json')):
            sys.exit('%s has other files in it, so it is left alone. Pick another folder.' % out)
        shutil.rmtree(out)
    for game in games:
        build_wiiu(game, os.path.join(out, 'wiiu', 'games', game.folder))
        build_3ds(game, os.path.join(out, '3ds'))
    write(os.path.join(out, 'wiiu', 'supported_titles.jsonc'),
          json.dumps({'version': 1, 'games': [supported_title(g) for g in games]}, ensure_ascii=False, indent=4) + '\n')
    write(os.path.join(out, 'starhub', 'tiers.json'), json.dumps(tier_table(games), separators=(',', ':')) + '\n')
    write(os.path.join(out, 'index.json'), json.dumps(index(games, out), ensure_ascii=False, indent=1) + '\n')


def main():
    parser = argparse.ArgumentParser(description='Makes each app\'s files from the game folders.')
    parser.add_argument('--out', default=os.path.join(repo.ROOT, 'out'))
    args = parser.parse_args()
    games, mistakes = [], []
    for path in repo.game_folders():
        game, errors, _ = check.check_game(path)
        games.append(game)
        mistakes += ['%s: %s' % (os.path.basename(path), error) for error in errors]
    mistakes += check.check_together([g for g in games if g])
    if mistakes:
        sys.exit('Nothing built. Fix these first:\n  ' + '\n  '.join(mistakes))
    build(games, args.out)
    print('%d games built in %s' % (len(games), args.out))


if __name__ == '__main__':
    main()
