"""Reads the game folders. Used by every other tool here; CONTRIBUTING.md describes the files."""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.path.join(ROOT, 'games')

PLATFORMS = ('wiiu', '3ds')
TIERS = {'bronze': 5, 'silver': 10, 'gold': 25}     # and the points each is worth

# The sizes each console shows. The suffix is the console that displays the picture, not the game's own.
ICON = {'wiiu': (128, 128), '3ds': (48, 48)}
BANNER = {'wiiu': (1280, 720), '3ds': (432, 240)}
PICTURE = {'wiiu': (128, 128), '3ds': (48, 48)}

CONDITIONS = 'conditions_3ds.txt'

LONGEST_3DS_ID = 31     # what fits in the 3DS app's icons.bin

# Optional, and only the 3DS app has them: shown for an achievement that has no picture of its own.
TROPHY, TROPHY_LOCKED = 'trophy_3ds.png', 'trophy_locked_3ds.png'

# Optional, and only the 3DS app has them: what a locked achievement shows instead of a grey copy of its own picture.
# LOCKED is for every achievement in the game; achievements/<ID>_locked_3ds.png is for one, and wins.
LOCKED = 'achievement_locked_3ds.png'


# Optional parts of achievements.jsonc that only StarPad reads: how its coins show the pictures, and the picture in the
# installed game's own files to show for achievements that have none.
STARPAD_ONLY = ('engrave', 'iconFromGame')

# Optional parts of game.jsonc's "wiiu": the plugin's own name for the game, if it isn't this one, and the first StarPad
# release whose plugin knows the game (older ones don't download it).
PLUGIN_ONLY = ('pluginName', 'needsRelease')


class BadGame(Exception):
    """A game folder that can't be read at all."""


TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.S)
COMMA = re.compile(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])')


def strip_comments(text):
    """JSON from JSONC: without // and /* */ comments, then without trailing commas. Text in quotes is kept."""
    text = TOKEN.sub(lambda m: m[0] if m[0].startswith('"') else ' ', text)
    return COMMA.sub(lambda m: m[0] if m[0].startswith('"') else '', text)


def read_jsonc(path):
    name = os.path.basename(path)
    try:
        with open(path, encoding='utf-8') as file:
            data = json.loads(strip_comments(file.read()))
    except FileNotFoundError:
        raise BadGame('%s is missing' % name) from None
    except UnicodeDecodeError:
        raise BadGame('%s is not saved as UTF-8' % name) from None
    except ValueError as error:
        raise BadGame('%s is not valid JSON: %s' % (name, error)) from None
    if not isinstance(data, dict):
        raise BadGame('%s should be one { ... } block' % name)
    return data


class Conditions:
    """A conditions_3ds.txt: the 3DS app's definitions.txt without the names, descriptions and points."""

    def __init__(self, text):
        self.lines = []         # (kind, ID or None, rest of the line); kind is 'other', 'directive' or 'condition'
        self.problems = []
        for number, line in enumerate(text.splitlines(), 1):
            words = line.split()
            if not words or words[0].startswith('#'):
                self.lines.append(('other', None, line))
            elif words[0].startswith('@'):
                self.lines.append(('directive', None, line))
                if words[0] == '@title':
                    self.problems.append('line %d: the name comes from game.jsonc, so leave out @title' % number)
            else:
                size = 1 if len(words) > 1 and (words[1].startswith('rc:') or words[1] == '@parts') else 3
                if len(words) != size + 1:
                    self.problems.append('line %d: expected an ID and its condition only (names and descriptions '
                                         'go in achievements.jsonc)' % number)
                    continue
                self.lines.append(('condition', words[0], ' '.join(words[1:])))

    def ids(self):
        return {id_ for kind, id_, _ in self.lines if kind == 'condition'}

    def mentioned(self):
        """The IDs that @part and @missable lines name."""
        found = set()
        for kind, _, line in self.lines:
            words = line.split()
            if kind == 'directive' and words[0] == '@part' and len(words) > 1:
                found.add(words[1])
            elif kind == 'directive' and words[0] == '@missable':
                found.update(words[1:])
        return found


class Game:
    def __init__(self, path):
        self.path = path
        self.folder = os.path.basename(os.path.normpath(path))
        self.info = read_jsonc(os.path.join(path, 'game.jsonc'))
        self.list = read_jsonc(os.path.join(path, 'achievements.jsonc'))
        self.achievements = self.list.get('achievements')
        if not isinstance(self.achievements, list) or not all(isinstance(a, dict) for a in self.achievements):
            raise BadGame('achievements.jsonc needs an "achievements" list')
        self.conditions = None
        if os.path.exists(self.file(CONDITIONS)):
            with open(self.file(CONDITIONS), encoding='utf-8') as file:
                self.conditions = Conditions(file.read())

    def file(self, *parts):
        return os.path.join(self.path, *parts)

    @property
    def name(self):
        return self.info.get('name')

    @property
    def plugin_name(self):
        return self.info.get('wiiu', {}).get('pluginName', self.name)

    def platforms(self):
        """The consoles the game came out on."""
        return [p for p in PLATFORMS if p in self.info]

    def releases(self, platform):
        return self.info.get(platform, {}).get('releases', [])

    def platforms_of(self, achievement):
        """The consoles an achievement can be earned on: all of the game's unless it says otherwise."""
        return achievement.get('platforms', self.platforms())

    def earned_on(self, platform):
        return [a for a in self.achievements if platform in self.platforms_of(a)]

    @staticmethod
    def points(achievement):
        return achievement.get('points', TIERS[achievement['tier']])

    @staticmethod
    def picture_id(achievement):
        """The ID its pictures are named after: its own, or another achievement's it shares them with."""
        return achievement.get('picture', achievement.get('id'))

    def icon(self, platform):
        return self.file('icon_%s.png' % platform)

    def banner(self, platform):
        return self.file('banner_%s.png' % platform)

    def picture(self, achievement, platform):
        return self.file('achievements', '%s_%s.png' % (self.picture_id(achievement), platform))

    def locked_name(self, achievement):
        return '%s_locked_3ds.png' % self.picture_id(achievement)

    def locked_picture(self, achievement):
        """The 3DS app's picture for an achievement while it's locked: its own, else the game's, else None (then the
        app shows its picture in grey)."""
        for path in (self.file('achievements', self.locked_name(achievement)), self.file(LOCKED)):
            if os.path.exists(path):
                return path
        return None


def game_folders(root=GAMES):
    return [os.path.join(root, name) for name in sorted(os.listdir(root))
            if os.path.isdir(os.path.join(root, name))]
