"""Makes each app's files from the game folders.

    python tools/build.py [--out folder]

    out/wiiu/                      StarPad: index.txt lists its files, and says which have changed
    out/wiiu/files/                one .starpack per game (its list, icon and pictures), titles.jsonc (every game and
                                   its title IDs) and lists.json (the names the Wii U plugin's pop-ups show)
    out/3ds/achievements/games/<TitleID>/
                                   the 3DS app, laid out as its own repository is: definitions.txt, icons.bin,
                                   hero.bin, title.smdh, trophy.bin, and version.txt for the other regions
    out/3ds/achievements/games/wiiu/<TitleID>/
                                   the Wii U games, which the 3DS app shows with what StarHub says the player unlocked:
                                   list.txt (definitions.txt without the conditions), the same pictures, and
                                   version.txt for the other regions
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
STARPACK_VERSION = 1
FIRST_3DS_RELEASE = 9               # the first StarPad release that shows 3DS games; older ones don't download them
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


def starpad_picture(game, path_of):
    """The picture StarPad shows: its own, or for a 3DS game without one, the 3DS app's as it is. None if neither is
    there. A Wii U game never falls back, so StarPad can still use the installed game's own icon."""
    for platform in ('wiiu',) if game.earned_on('wiiu') else ('wiiu', '3ds'):
        if os.path.exists(path_of(platform)):
            return path_of(platform)
    return None


def achievement_picture(game, achievement):
    return starpad_picture(game, lambda platform: game.picture(achievement, platform))


def needs_release(game):
    """The first StarPad release that can use the game, or 0 for any."""
    return game.info.get('wiiu', {}).get('needsRelease', 0) if game.earned_on('wiiu') else FIRST_3DS_RELEASE


def achievement_list(game):
    """The game's achievements.jsonc as StarPad reads it."""
    top = {'version': 1}
    top.update((k, game.list[k]) for k in repo.STARPAD_ONLY if k in game.list)
    top['game'] = game.name
    top['pluginName'] = game.plugin_name
    rows = []
    for a in game.achievements:
        row = {k: a[k] for k in ('id', 'gameIndex', 'tier', 'name', 'description') if k in a}
        if achievement_picture(game, a):
            row['image'] = 'images/%s.png' % game.picture_id(a)
        rows.append(row)
    text = '{\n' + ''.join('    %s: %s,\n' % (one_line(k), one_line(v)) for k, v in top.items())
    return text + '    "achievements": [\n' + ',\n'.join('        ' + one_line(r) for r in rows) + '\n    ]\n}\n'


def fnv1a(data):
    value = 0x811C9DC5
    for byte in data:
        value = (value ^ byte) * 0x01000193 & 0xFFFFFFFF
    return value


def starpack(entries):
    """One file holding several, so StarPad can read any of them without the rest. Big-endian: 'SPAK', version, count
    and the index's size (u32 each); for each file its name's length (u16), its name, then its offset, its size and its
    FNV-1a (u32 each); then the files."""
    names = [name.encode('utf-8') for name in entries]
    size = sum(2 + len(name) + 12 for name in names)
    index, place = bytearray(), 16 + size
    for name, data in zip(names, entries.values()):
        index += struct.pack('>H', len(name)) + name + struct.pack('>III', place, len(data), fnv1a(data))
        place += len(data)
    return b'SPAK' + struct.pack('>III', STARPACK_VERSION, len(entries), size) + index + b''.join(entries.values())


def game_pack(game):
    entries = {'achievements.jsonc': achievement_list(game).encode('utf-8')}
    icon = starpad_picture(game, game.icon)
    if icon:
        with Image.open(icon) as image:
            entries['icon.tga'] = tga(image)
    for a in game.achievements:
        picture = achievement_picture(game, a)
        if picture:
            with open(picture, 'rb') as file:
                entries['images/%s.png' % game.picture_id(a)] = file.read()
    return starpack(entries)


def supported_title(game):
    """The game's entry in StarPad's titles.jsonc, with the consoles it can be earned on."""
    earned = [p for p in game.platforms() if game.earned_on(p)]
    releases = []
    for platform in earned:
        for release in game.releases(platform):
            releases.append({k: v for k, v in release.items() if k != 'shifts'})
    title = {'name': game.name, 'folder': game.folder, 'platforms': earned, 'releases': releases}
    wiiu = game.info.get('wiiu', {})
    title.update((k, wiiu[k]) for k in repo.PLUGIN_ONLY if k in wiiu)
    if needs_release(game):
        title['needsRelease'] = needs_release(game)
    return title


def plugin_lists(games):
    """The plugin's lists/achievements.json: the English names and descriptions, by the plugin's name for each game."""
    def text(value):
        return value['en'].replace('\t', ' ').replace('\r', ' ').replace('\n', ' ')

    blocks = []
    for name, game in sorted((game.plugin_name, game) for game in games if game.earned_on('wiiu')):
        rows = [{'id': a['id'], 'name': text(a['name']), 'description': text(a['description'])}
                for a in game.earned_on('wiiu')]
        blocks.append(' %s: [\n%s\n ]' % (one_line(name), ',\n'.join('  ' + one_line(row) for row in rows)))
    return '{"version": 1, "games": {\n' + ',\n'.join(blocks) + '\n}}\n'


def build_wiiu(games, out):
    """StarPad's download. Every file has part of its SHA-256 in its name, so a changed file never has the address of
    the one it replaces, and a copy that a server on the way still holds is never mistaken for it. index.txt:

        #STARPAD-GAMES|1
        <kind>|<name>|<path beside index.txt>|<sha256>|<bytes>|<the StarPad release it needs, or 0>

    kind is PACK (a game, named after its folder), LISTS or TITLES. TITLES is last: StarPad installs in this order, so
    a game is only listed once its pack is there."""
    titles = {'version': 1, 'games': [supported_title(g) for g in games]}
    files = [('PACK', g.folder, '.starpack', game_pack(g), needs_release(g)) for g in games]
    files.append(('LISTS', 'lists', '.json', plugin_lists(games).encode('utf-8'), 0))
    files.append(('TITLES', 'titles', '.jsonc',
                  (json.dumps(titles, ensure_ascii=False, indent=4) + '\n').encode('utf-8'), 0))
    lines = ['#STARPAD-GAMES|1']
    for kind, name, extension, data, release in files:
        sha = hashlib.sha256(data).hexdigest()
        path = 'files/%s-%s%s' % (name, sha[:12], extension)
        write(os.path.join(out, path), data)
        lines.append('|'.join((kind, name, path, sha, str(len(data)), str(release))))
    write(os.path.join(out, 'index.txt'), '\n'.join(lines) + '\n')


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


def icons_bin(game, achievements=None):
    """The format is in the 3DS app's sysmodule/tracker/source/icons.h. Pictures used twice are stored once. A Wii U
    achievement whose ID is too long for it is left out, so the app shows that one without its picture. Each entry has
    its picture while locked too, if the game has one (repo.Game.locked_picture); without, the app makes a grey one.
    achievements: the ones to give pictures (all of the game's if None)."""
    entries = [a for a in (game.achievements if achievements is None else achievements)
               if len(a['id']) <= repo.LONGEST_3DS_ID and os.path.exists(game.picture(a, '3ds'))]
    index = bytearray(b'A3IC' + struct.pack('<HH', 1, len(entries)))
    body, places = bytearray(), {}

    def place(source):
        if source not in places:
            places[source] = 8 + 40 * len(entries) + len(body)
            with Image.open(source) as image:
                body.extend(tiled565(image))
        return places[source]

    for a in entries:
        unlocked = place(game.picture(a, '3ds'))
        locked = game.locked_picture(a)
        index += a['id'].encode('ascii').ljust(32, b'\0') + struct.pack('<II', unlocked, place(locked) if locked else 0)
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


def wiiu_list(game):
    """The 3DS app's list.txt for a Wii U game: its definitions.txt without the conditions. The 3DS can't earn them,
    so the app only shows them, with what StarHub says the player unlocked on a Wii U."""
    lines = ['# %s for Wii U: earned on a Wii U, shown by the 3DS app' % game.name, '@title ' + game.name]
    for a in game.earned_on('wiiu'):
        lines.append('%s %s | %s | %d' % (a['id'], a['name']['en'], a['description']['en'], game.points(a)))
    return '\n'.join(lines) + '\n'


def build_3ds(game, out):
    """The game's folder for the 3DS app: one for 3DS and one for Wii U, if it is earned on that console."""
    games = os.path.join(out, 'achievements', 'games')
    if game.earned_on('3ds'):
        build_3ds_folder(game, games, game.releases('3ds'), 'definitions.txt', definitions(game), game.achievements)
    if game.earned_on('wiiu') and game.releases('wiiu'):
        build_3ds_folder(game, os.path.join(games, 'wiiu'), game.releases('wiiu'), 'list.txt', wiiu_list(game),
                         game.earned_on('wiiu'))


def build_3ds_folder(game, root, releases, list_name, text, achievements):
    main = releases[0]['titleId']
    folder = os.path.join(root, main)
    if len(text.encode('utf-8')) > MOST_DEFINITIONS:
        sys.exit('%s: %s is over the 3DS app\'s 64 KB' % (game.folder, list_name))
    write(os.path.join(folder, list_name), text)
    for release in releases[1:]:
        which = ', '.join(release[k] for k in ('region', 'productCode') if k in release) or 'another release'
        shared = '%s game' % releases[0]['region'] if 'region' in releases[0] else 'main game'
        lines = ["# %s (%s): the %s's achievements and progress" % (game.name, which, shared), 'game ' + main]
        lines += ['shift ' + shift for shift in release.get('shifts', [])]
        write(os.path.join(root, release['titleId'], 'version.txt'), '\n'.join(lines) + '\n')
    if any(os.path.exists(game.picture(a, '3ds')) for a in achievements):
        write(os.path.join(folder, 'icons.bin'), icons_bin(game, achievements))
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
        build_3ds(game, os.path.join(out, '3ds'))
    build_wiiu(games, os.path.join(out, 'wiiu'))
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
