"""Writes a game folder's two lists in the layout CONTRIBUTING.md shows. Shared by the import tools."""
import json
import os


def dumps(value):
    return json.dumps(value, ensure_ascii=False)


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as file:
        file.write(text)


def write_game(folder, name, releases):
    """releases: {"wiiu": [...], "3ds": [...]}, only the consoles the game came out on."""
    text = '{\n    "name": %s' % dumps(name)
    for platform, items in releases.items():
        text += ',\n    "%s": {\n        "releases": [\n' % platform
        text += ',\n'.join('            ' + dumps(item) for item in items) + '\n        ]\n    }'
    write_text(os.path.join(folder, 'game.jsonc'), text + '\n}\n')


def write_achievements(folder, comments, achievements, options=None):
    """options: what goes above the achievements, such as {"engrave": "always"}."""
    text = ''.join(('// ' + line).rstrip() + '\n' for line in comments) + '{\n'
    text += ''.join('    %s: %s,\n' % (dumps(k), dumps(v)) for k, v in (options or {}).items())
    text += '    "achievements": [\n' + ',\n'.join('        ' + dumps(a) for a in achievements) + '\n    ]\n}\n'
    write_text(os.path.join(folder, 'achievements.jsonc'), text)
