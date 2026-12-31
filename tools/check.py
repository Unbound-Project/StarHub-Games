"""Checks the game folders: every mistake, then every picture still needed.

    python tools/check.py [game folder name ...]

Mistakes fail the check. Missing pictures don't: a game can go in before all of its art is found.
"""
import os
import re
import sys

from PIL import Image

import repo

FOLDER = re.compile(r'[A-Za-z0-9]{1,63}\Z')
ID = re.compile(r'[A-Za-z0-9_-]{1,63}\Z')           # 63 characters is StarHub's limit
TITLE_ID = {'wiiu': re.compile(r'00050000[0-9A-F]{8}\Z'), '3ds': re.compile(r'00040000[0-9A-F]{8}\Z')}
SHIFT = re.compile(r'0x[0-9A-F]{8} 0x[0-9A-F]{8} [+-]0x[0-9A-F]+\Z')
MOST_ACHIEVEMENTS = 256                             # the 3DS app's icons.bin
LONGEST_TEXT = 200                                  # StarHub's limit for a name
GAME_FILES = {'game.jsonc', 'achievements.jsonc', repo.CONDITIONS, 'achievements',
              repo.TROPHY, repo.TROPHY_LOCKED, repo.LOCKED}
GAME_FILES |= {'%s_%s.png' % (kind, p) for kind in ('icon', 'banner') for p in repo.PLATFORMS}


def is_text(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= LONGEST_TEXT and '|' not in value and '\n' not in value


def check_picture(path, size, label, errors, missing):
    if not os.path.exists(path):
        missing.append('%s (%dx%d)' % ((label,) + size))
        return
    try:
        with Image.open(path) as image:
            image.load()
            if image.format != 'PNG':
                errors.append('%s is not really a PNG' % label)
            elif image.size != size:
                errors.append('%s is %dx%d, not %dx%d' % ((label,) + image.size + size))
    except OSError:
        errors.append('%s is damaged' % label)


def check_info(game, errors):
    if not FOLDER.match(game.folder):
        errors.append('the folder name may only have letters and digits, like MarioKart7')
    if not is_text(game.name):
        errors.append('game.jsonc needs a "name" of up to %d characters' % LONGEST_TEXT)
    unknown = set(game.info) - {'name'} - set(repo.PLATFORMS)
    if unknown:
        errors.append('game.jsonc has unknown entries: %s' % ', '.join(sorted(unknown)))
    if not game.platforms():
        errors.append('game.jsonc needs "wiiu", "3ds" or both')
    for platform in game.platforms():
        releases = game.info[platform].get('releases') if isinstance(game.info[platform], dict) else None
        if not isinstance(releases, list) or not releases or not all(isinstance(r, dict) for r in releases):
            errors.append('game.jsonc: "%s" needs its "releases"' % platform)
            game.info[platform] = {'releases': []}
            continue
        entries = {'releases'} | (set(repo.PLUGIN_ONLY) if platform == 'wiiu' else set())
        if set(game.info[platform]) - entries:
            errors.append('game.jsonc: "%s" has unknown entries: %s'
                          % (platform, ', '.join(sorted(set(game.info[platform]) - entries))))
        for release in releases:
            if not TITLE_ID[platform].match(str(release.get('titleId'))):
                errors.append('game.jsonc: %r is not a %s title ID in capitals' % (release.get('titleId'), platform))
            for shift in release.get('shifts', []):
                if not SHIFT.match(shift):
                    errors.append('game.jsonc: unreadable shift %r' % shift)
    if 'wiiu' in game.platforms():
        if not is_text(game.info['wiiu'].get('pluginName', 'none')):
            errors.append('game.jsonc: "pluginName" needs text')
        needs = game.info['wiiu'].get('needsRelease', 0)
        if type(needs) is not int or not 0 <= needs < 10000:
            errors.append('game.jsonc: "needsRelease" must be a StarPad release number')


def check_achievements(game, errors):
    seen = {}
    for number, a in enumerate(game.achievements, 1):
        id_ = a.get('id')
        if not isinstance(id_, str) or not ID.match(id_):
            errors.append('achievement %d: the ID %r must be 1-63 letters, digits, _ or -' % (number, id_))
            continue
        if id_.lower() in seen:
            errors.append('%s is used twice' % id_)
        seen[id_.lower()] = id_
        if a.get('tier') not in repo.TIERS:
            errors.append('%s: "tier" must be bronze, silver or gold' % id_)
        if 'points' in a and (type(a['points']) is not int or not 0 <= a['points'] <= 100):
            errors.append('%s: "points" must be a whole number up to 100' % id_)
        for field in ('name', 'description'):
            texts = a.get(field)
            if not isinstance(texts, dict) or 'en' not in texts or not all(is_text(t) for t in texts.values()):
                errors.append('%s: "%s" needs English text ("en"), up to %d characters and without |'
                              % (id_, field, LONGEST_TEXT))
        platforms = game.platforms_of(a)
        if not isinstance(platforms, list) or not platforms or set(platforms) - set(game.platforms()):
            errors.append('%s: "platforms" must list consoles that game.jsonc has' % id_)
            a['platforms'] = []
        elif '3ds' in platforms and len(id_) > repo.LONGEST_3DS_ID:
            errors.append('%s: an ID earned on 3DS can have up to %d characters' % (id_, repo.LONGEST_3DS_ID))
    for a in game.achievements:
        if game.picture_id(a) not in seen.values():
            errors.append('%s: "picture" must be the ID of an achievement here' % a.get('id'))
    if len(game.achievements) > MOST_ACHIEVEMENTS:
        errors.append('%d achievements: the most is %d' % (len(game.achievements), MOST_ACHIEVEMENTS))


def check_conditions(game, errors):
    needed = {a.get('id') for a in game.earned_on('3ds')}
    have = game.conditions.ids() if game.conditions else set()
    if game.conditions:
        errors.extend('%s %s' % (repo.CONDITIONS, problem) for problem in game.conditions.problems)
        stray = (have | game.conditions.mentioned()) - needed
        if stray:
            errors.append('%s has conditions for achievements not earned on 3DS: %s'
                          % (repo.CONDITIONS, ', '.join(sorted(stray))))
    if needed - have:
        errors.append('no 3DS condition for: %s. Add it to %s, or give the achievement "platforms": ["wiiu"]'
                      % (', '.join(sorted(map(str, needed - have))), repo.CONDITIONS))


def check_files(game, errors, missing):
    for platform in repo.PLATFORMS:
        check_picture(game.icon(platform), repo.ICON[platform], 'icon_%s.png' % platform, errors, missing)
        check_picture(game.banner(platform), repo.BANNER[platform], 'banner_%s.png' % platform, errors, missing)
    for name in (repo.TROPHY, repo.TROPHY_LOCKED, repo.LOCKED):
        if os.path.exists(game.file(name)):
            check_picture(game.file(name), repo.PICTURE['3ds'], name, errors, missing)
    if os.path.exists(game.file(repo.TROPHY_LOCKED)) and not os.path.exists(game.file(repo.TROPHY)):
        errors.append('%s needs %s beside it' % (repo.TROPHY_LOCKED, repo.TROPHY))
    expected, absent = set(), {p: 0 for p in repo.PLATFORMS}
    for id_ in dict.fromkeys(str(game.picture_id(a)) for a in game.achievements):
        for platform in repo.PLATFORMS:
            name = '%s_%s.png' % (id_, platform)
            expected.add(name)
            gone = []
            check_picture(game.file('achievements', name), repo.PICTURE[platform], name, errors, gone)
            absent[platform] += len(gone)
        # Its own picture while locked (3DS only, optional): needs the picture it stands in for.
        locked = '%s_locked_3ds.png' % id_
        if os.path.exists(game.file('achievements', locked)):
            expected.add(locked)
            check_picture(game.file('achievements', locked), repo.PICTURE['3ds'], locked, errors, [])
            if not os.path.exists(game.file('achievements', '%s_3ds.png' % id_)):
                errors.append('%s needs %s_3ds.png beside it' % (locked, id_))
    pictures = len(dict.fromkeys(str(game.picture_id(a)) for a in game.achievements))
    for platform, count in absent.items():
        if count:
            missing.append('%d of %d achievement pictures for %s (%dx%d)' % (
                (count, pictures, platform) + repo.PICTURE[platform]))
    stray = set(os.listdir(game.path)) - GAME_FILES
    folder = game.file('achievements')
    if os.path.isdir(folder):
        stray |= {'achievements/' + name for name in set(os.listdir(folder)) - expected}
    if stray:
        errors.append('files that nothing uses: %s' % ', '.join(sorted(stray)))


def check_game(path):
    """Returns (game or None, mistakes, missing pictures)."""
    errors, missing = [], []
    try:
        game = repo.Game(path)
    except repo.BadGame as error:
        return None, [str(error)], []
    check_info(game, errors)
    check_achievements(game, errors)
    check_conditions(game, errors)
    check_files(game, errors, missing)
    return game, errors, missing


def check_together(games):
    """What must be unique across every game: StarHub tells achievements and games apart by these."""
    errors, ids, titles = [], {}, {}
    for game in games:
        for a in game.achievements:
            other = ids.setdefault(str(a.get('id')).lower(), game.folder)
            if other != game.folder:
                errors.append('the ID %s is in both %s and %s' % (a.get('id'), other, game.folder))
        for platform in game.platforms():
            for release in game.releases(platform):
                title = str(release.get('titleId'))
                if title in titles:
                    errors.append('the title ID %s is listed twice (%s, %s)' % (title, titles[title], game.folder))
                titles[title] = game.folder
    return errors


def main():
    paths = repo.game_folders()
    wanted = set(sys.argv[1:])
    unknown = wanted - {os.path.basename(p) for p in paths}
    if unknown:
        sys.exit('No such game folder: ' + ', '.join(sorted(unknown)))
    games, failed = [], False
    for path in paths:
        game, errors, missing = check_game(path)
        if game:
            games.append(game)
        if wanted and os.path.basename(path) not in wanted:
            continue
        failed |= bool(errors)
        count = '%d achievements' % len(game.achievements) if game else 'unreadable'
        print('%s: %s, %s' % (os.path.basename(path), count, 'MISTAKES' if errors else 'OK'))
        for error in errors:
            print('  mistake: ' + error)
        for item in missing:
            print('  still needed: ' + item)
        if game and '3ds' in game.platforms() and not game.earned_on('3ds'):
            print('  still needed: unlock conditions for the 3DS version')
    for error in check_together(games):
        failed = True
        print('mistake: ' + error)
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
