"""Tests of the tools, on the template and on small made-up games."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(1, os.path.join(ROOT, 'tools', 'import'))
import build
import check
import from_3ds
import make_3ds_images
import repo

TEMPLATE = os.path.join(ROOT, 'template', 'MyGame')


class WithGame(unittest.TestCase):
    """Each test gets its own copy of the template, with every _wiiu picture."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.path = os.path.join(self.root, 'MyGame')
        shutil.copytree(TEMPLATE, self.path)
        os.makedirs(os.path.join(self.path, 'achievements'), exist_ok=True)
        self.save('icon_wiiu.png', (128, 128), 'red')
        self.save('banner_wiiu.png', (1280, 720), 'green')
        self.save('achievements/MYGAME_FIRST_WIN_wiiu.png', (128, 128), 'blue')
        self.save('achievements/MYGAME_TOUCH_PRO_wiiu.png', (128, 128), (0, 0, 0, 0))

    def save(self, name, size, colour):
        Image.new('RGBA', size, colour).save(os.path.join(self.path, name))

    def edit(self, name, old, new):
        path = os.path.join(self.path, name)
        with open(path, encoding='utf-8') as file:
            text = file.read()
        self.assertIn(old, text)
        with open(path, 'w', encoding='utf-8', newline='\n') as file:
            file.write(text.replace(old, new))

    def mistakes(self):
        return ' / '.join(check.check_game(self.path)[1])


class Reading(unittest.TestCase):
    def test_comments_and_trailing_commas(self):
        text = '{"a": "// kept, ]", /* gone */ "b": [1, 2,\n // [3], ]\n], // end\n}'
        self.assertEqual(json.loads(repo.strip_comments(text)), {'a': '// kept, ]', 'b': [1, 2]})

    def test_quotes_inside_text(self):
        self.assertEqual(json.loads(repo.strip_comments(r'{"a": "say \"// hi\",}"}')), {'a': 'say "// hi",}'})


class Checking(WithGame):
    def test_the_template_passes(self):
        self.assertEqual(self.mistakes(), '')

    def test_missing_pictures_are_not_mistakes(self):
        os.remove(os.path.join(self.path, 'icon_wiiu.png'))
        _, errors, missing = check.check_game(self.path)
        self.assertEqual(errors, [])
        self.assertIn('icon_wiiu.png (128x128)', missing)

    def test_wrong_size(self):
        self.save('icon_wiiu.png', (64, 64), 'red')
        self.assertIn('icon_wiiu.png is 64x64, not 128x128', self.mistakes())

    def test_long_id(self):
        self.edit('achievements.jsonc', '"id": "MYGAME_TOUCH_PRO"', '"id": "%s"' % ('A' * 64))
        self.assertIn('1-63', self.mistakes())

    def test_longer_ids_only_on_wii_u(self):
        self.edit('achievements.jsonc', '"id": "MYGAME_TOUCH_PRO"', '"id": "%s"' % ('A' * 32))
        self.assertNotIn('up to 31', self.mistakes())
        self.edit('achievements.jsonc', '"id": "MYGAME_STREETPASS"', '"id": "%s"' % ('B' * 32))
        self.assertIn('B' * 32 + ': an ID earned on 3DS can have up to 31', self.mistakes())

    def test_repeated_id(self):
        self.edit('achievements.jsonc', '"id": "MYGAME_TOUCH_PRO"', '"id": "mygame_first_win"')
        self.assertIn('used twice', self.mistakes())

    def test_unknown_tier(self):
        self.edit('achievements.jsonc', '"tier": "gold"', '"tier": "platinum"')
        self.assertIn('"tier" must be', self.mistakes())

    def test_3ds_achievement_without_a_condition(self):
        self.edit('conditions_3ds.txt', 'MYGAME_STREETPASS rc:0xH1618fd9c=2', '')
        self.assertIn('no 3DS condition for: MYGAME_STREETPASS', self.mistakes())

    def test_condition_for_a_wii_u_achievement(self):
        self.edit('conditions_3ds.txt', 'MYGAME_STREETPASS rc', 'MYGAME_TOUCH_PRO rc:0xH0=1\nMYGAME_STREETPASS rc')
        self.assertIn('not earned on 3DS: MYGAME_TOUCH_PRO', self.mistakes())

    def test_name_left_in_a_condition(self):
        self.edit('conditions_3ds.txt', '0x0812AC10 4 1', '0x0812AC10 4 1 First Win | Win a race.')
        self.assertIn('go in achievements.jsonc', self.mistakes())

    def test_plugin_entries(self):
        self.edit('game.jsonc', '"wiiu": {', '"wiiu": {"pluginName": "My Game", "needsRelease": 8,')
        self.assertEqual(self.mistakes(), '')
        self.edit('game.jsonc', '"needsRelease": 8', '"needsRelease": "8"')
        self.assertIn('needsRelease', self.mistakes())
        self.edit('game.jsonc', '"needsRelease"', '"needRelease"')
        self.assertIn('unknown entries: needRelease', self.mistakes())

    def test_unused_file(self):
        self.save('achievements/OLD_wiiu.png', (128, 128), 'red')
        self.assertIn('achievements/OLD_wiiu.png', self.mistakes())

    def test_locked_trophy_alone(self):
        self.save(repo.TROPHY_LOCKED, (48, 48), 'red')
        self.assertIn('needs trophy_3ds.png', self.mistakes())

    def test_locked_pictures(self):
        self.save(repo.LOCKED, (48, 48), 'red')
        self.save('achievements/MYGAME_FIRST_WIN_3ds.png', (48, 48), 'blue')
        self.save('achievements/MYGAME_FIRST_WIN_locked_3ds.png', (48, 48), 'grey')
        self.assertEqual(self.mistakes(), '')

    def test_locked_picture_mistakes(self):
        self.save(repo.LOCKED, (48, 40), 'red')
        self.save('achievements/OLD_locked_3ds.png', (48, 48), 'red')
        self.save('achievements/MYGAME_TOUCH_PRO_locked_3ds.png', (48, 48), 'red')
        mistakes = self.mistakes()
        self.assertIn('achievement_locked_3ds.png is 48x40, not 48x48', mistakes)
        self.assertIn('achievements/OLD_locked_3ds.png', mistakes)
        self.assertIn('MYGAME_TOUCH_PRO_locked_3ds.png needs MYGAME_TOUCH_PRO_3ds.png beside it', mistakes)

    def test_broken_json_names_the_file(self):
        self.edit('game.jsonc', '"name"', 'name')
        self.assertIn('game.jsonc is not valid JSON', self.mistakes())

    def test_same_id_in_two_games(self):
        other = os.path.join(self.root, 'Other')
        shutil.copytree(self.path, other)
        errors = check.check_together([repo.Game(self.path), repo.Game(other)])
        self.assertTrue(any('MYGAME_FIRST_WIN' in e for e in errors))
        self.assertTrue(any('0005000010000000' in e for e in errors))


class Importing(unittest.TestCase):
    def test_other_regions_and_editions(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        for title, text in (('01', '# Game (Japan, CTR-P-AAAJ): notes.\ngame  00\n'),
                            ('02', '# Game Gold Edition (USA, CTR-P-BBBE): notes.\ngame 00\n'
                                   'shift 0x00000001 0x00000002 +0x10     # why\n'),
                            ('03', '# Another game\ngame 99\n')):
            os.mkdir(os.path.join(root, title))
            with open(os.path.join(root, title, 'version.txt'), 'w', encoding='utf-8') as file:
                file.write(text)
        self.assertEqual(list(from_3ds.other_releases(root, '00')), [
            {'titleId': '01', 'region': 'JPN', 'productCode': 'CTR-P-AAAJ'},
            {'titleId': '02', 'region': 'USA', 'productCode': 'CTR-P-BBBE', 'notes': 'Gold Edition',
             'shifts': ['0x00000001 0x00000002 +0x10']}])


class Shrinking(WithGame):
    def test_sizes_and_transparency(self):
        game = repo.Game(self.path)
        self.assertEqual(len(make_3ds_images.make(game)), 4)
        self.assertEqual(self.mistakes(), '')
        with Image.open(game.picture(game.achievements[1], '3ds')) as image:
            self.assertEqual(image.getpixel((24, 24))[3], 0)

    def test_hand_drawn_ones_are_kept(self):
        self.save('icon_3ds.png', (48, 48), 'white')
        game = repo.Game(self.path)
        make_3ds_images.make(game)
        with Image.open(game.icon('3ds')) as image:
            self.assertEqual(image.convert('RGB').getpixel((0, 0)), (255, 255, 255))


class Building(WithGame):
    def setUp(self):
        super().setUp()
        self.game = repo.Game(self.path)
        make_3ds_images.make(self.game)
        self.out = os.path.join(self.root, 'out')
        build.build([self.game], self.out)

    def read(self, *parts):
        with open(os.path.join(self.out, *parts), 'rb') as file:
            return file.read()

    def test_definitions(self):
        text = self.read('3ds', 'achievements', 'games', '0004000000000000', 'definitions.txt').decode()
        self.assertIn('@title My Game\n', text)
        self.assertIn('MYGAME_FIRST_WIN 0x0812AC10 4 1 First Win | Win a race. | 5\n', text)
        self.assertIn('MYGAME_STREETPASS rc:0xH1618fd9c=2 Passing By | Race someone met through StreetPass. | 25\n', text)
        self.assertNotIn('TOUCH_PRO', text)

    def test_other_region(self):
        text = self.read('3ds', 'achievements', 'games', '0004000000000100', 'version.txt').decode()
        self.assertIn('game 0004000000000000\nshift 0x08000000 0x08010000 +0x40\n', text)

    def test_icons(self):
        data = self.read('3ds', 'achievements', 'games', '0004000000000000', 'icons.bin')
        self.assertEqual(struct.unpack_from('<4sHH', data), (b'A3IC', 1, 3))
        first, touch, street = (struct.unpack_from('<I', data, 8 + 40 * i + 32)[0] for i in range(3))
        self.assertEqual(first, street)                                 # a shared picture is stored once
        self.assertEqual(struct.unpack_from('<H', data, first)[0], 0x001F)
        self.assertEqual(struct.unpack_from('<H', data, touch)[0], 0)    # see-through
        self.assertEqual(len(data), 8 + 3 * 40 + 2 * 4608)

    def test_other_3ds_files(self):
        hero = self.read('3ds', 'achievements', 'games', '0004000000000000', 'hero.bin')
        self.assertEqual((len(hero), hero[:3]), (432 * 240 * 3, bytes((0, 128, 0))))
        smdh = self.read('3ds', 'achievements', 'games', '0004000000000000', 'title.smdh')
        self.assertEqual((len(smdh), smdh[:4]), (0x36C0, b'SMDH'))
        self.assertTrue(smdh[8:].startswith('My Game\0'.encode('utf-16-le')))

    def test_trophy(self):
        folder = ('3ds', 'achievements', 'games', '0004000000000000')
        self.assertFalse(os.path.exists(os.path.join(self.out, *folder, 'trophy.bin')))
        self.save(repo.TROPHY, (48, 48), (0, 0, 255, 255))
        build.build([self.game], self.out)
        data = self.read(*folder, 'trophy.bin')
        self.assertEqual((len(data), struct.unpack_from('<H', data)[0]), (9216, 0x001F))
        grey = 29 * 45 // 100                                       # blue as grey, dimmed
        self.assertEqual(struct.unpack_from('<H', data, 4608)[0], grey >> 3 << 11 | grey >> 2 << 5 | grey >> 3)
        self.save(repo.TROPHY_LOCKED, (48, 48), (0, 0, 0, 0))
        build.build([self.game], self.out)
        self.assertEqual(self.read(*folder, 'trophy.bin')[4608:], bytes(4608))

    def test_a_wii_u_only_game_goes_to_the_3ds_app_as_a_wii_u_game(self):
        os.remove(os.path.join(self.path, repo.CONDITIONS))
        game = repo.Game(self.path)
        for a in game.achievements:
            a['platforms'] = ['wiiu']
        build.build([game], self.out)
        games = os.path.join(self.out, '3ds', 'achievements', 'games')
        self.assertEqual(sorted(os.listdir(os.path.join(self.out, '3ds'))), ['achievements'])
        self.assertEqual(sorted(os.listdir(games)), ['wiiu'])
        self.assertEqual(sorted(os.listdir(os.path.join(games, 'wiiu'))), ['0005000010000000', '0005000010000100'])
        self.assertEqual(sorted(os.listdir(os.path.join(games, 'wiiu', '0005000010000000'))),
                         ['hero.bin', 'icons.bin', 'list.txt', 'title.smdh'])

    def test_wii_u_list(self):
        folder = ('3ds', 'achievements', 'games', 'wiiu', '0005000010000000')
        text = self.read(*folder, 'list.txt').decode()
        self.assertEqual(text.splitlines()[1:], [
            '@title My Game',
            'MYGAME_FIRST_WIN First Win | Win a race. | 5',
            'MYGAME_TOUCH_PRO Touch Pro | Win a race with the GamePad. | 10'])      # no 3DS-only one, no conditions
        self.assertTrue(text.startswith('#'))
        self.assertEqual(self.read('3ds', 'achievements', 'games', 'wiiu', '0005000010000100', 'version.txt').decode(),
                         "# My Game (EUR, WUP-P-XXXP): the USA game's achievements and progress\n"
                         'game 0005000010000000\n')
        data = self.read(*folder, 'icons.bin')
        ids = [struct.unpack_from('<32s', data, 8 + 40 * i)[0].rstrip(b'\0').decode()
               for i in range(struct.unpack_from('<H', data, 6)[0])]
        self.assertEqual(ids, ['MYGAME_FIRST_WIN', 'MYGAME_TOUCH_PRO'])
        self.assertEqual(self.read(*folder, 'hero.bin'),
                         self.read('3ds', 'achievements', 'games', '0004000000000000', 'hero.bin'))

    def test_a_3ds_only_game_has_no_wii_u_folder(self):
        game = repo.Game(self.path)
        del game.info['wiiu']
        for a in game.achievements:
            a['platforms'] = ['3ds']
        build.build([game], self.out)
        self.assertNotIn('wiiu', os.listdir(os.path.join(self.out, '3ds', 'achievements', 'games')))

    def starpad_files(self):
        """index.txt's lines by name, after checking each file against its line."""
        lines = self.read('wiiu', 'index.txt').decode().splitlines()
        self.assertEqual(lines[0], '#STARPAD-GAMES|1')
        found = {}
        for line in lines[1:]:
            kind, name, path, sha, size, release = line.split('|')
            data = self.read('wiiu', *path.split('/'))
            self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (int(size), sha))
            self.assertIn(sha[:12], path)
            found[name] = (kind, data, int(release))
        return found

    def starpad_pack(self):
        data = self.starpad_files()['MyGame'][1]
        magic, version, count, size = struct.unpack_from('>4sIII', data)
        self.assertEqual((magic, version), (b'SPAK', 1))
        entries, at = {}, 16
        for _ in range(count):
            length, = struct.unpack_from('>H', data, at)
            name = data[at + 2:at + 2 + length].decode()
            offset, bytes_, check_ = struct.unpack_from('>III', data, at + 2 + length)
            entries[name], at = data[offset:offset + bytes_], at + 14 + length
            self.assertEqual(build.fnv1a(entries[name]), check_)
        self.assertEqual(at, 16 + size)
        self.assertEqual(build.fnv1a(b'a'), 0xE40C292C)     # the published value for "a"
        return entries

    def test_starpad_pack(self):
        pack = self.starpad_pack()
        self.assertEqual(list(pack), ['achievements.jsonc', 'icon.tga', 'images/MYGAME_FIRST_WIN.png',
                                      'images/MYGAME_TOUCH_PRO.png'])
        with open(os.path.join(self.path, 'achievements', 'MYGAME_FIRST_WIN_wiiu.png'), 'rb') as file:
            self.assertEqual(pack['images/MYGAME_FIRST_WIN.png'], file.read())
        self.assertEqual(len(pack['icon.tga']), 18 + 128 * 128 * 4)

    def test_starpad_index(self):
        self.game.info['wiiu'].update(pluginName='My Game (plugin)', needsRelease=9)
        build.build([self.game], self.out)
        files = self.starpad_files()
        self.assertEqual({name: (kind, release) for name, (kind, _, release) in files.items()},
                         {'MyGame': ('PACK', 9), 'lists': ('LISTS', 0), 'titles': ('TITLES', 0)})
        self.assertEqual(list(files)[-1], 'titles')
        title, = json.loads(files['titles'][1])['games']
        self.assertEqual((title['name'], title['folder'], title['pluginName'], title['needsRelease']),
                         ('My Game', 'MyGame', 'My Game (plugin)', 9))
        lists = json.loads(files['lists'][1])['games']
        self.assertEqual([a['id'] for a in lists['My Game (plugin)']], ['MYGAME_FIRST_WIN', 'MYGAME_TOUCH_PRO'])

    def test_starpad_build_is_repeatable(self):
        first = self.read('wiiu', 'index.txt')
        build.build([self.game], self.out)
        self.assertEqual(self.read('wiiu', 'index.txt'), first)

    def make_3ds_only(self):
        for a in self.game.achievements:
            a['platforms'] = ['3ds']

    def test_starpad_gets_3ds_games_from_the_release_that_shows_them(self):
        self.make_3ds_only()
        self.game.info['wiiu']['needsRelease'] = 1      # about the plugin, which has no part in a 3DS game
        build.build([self.game], self.out)
        files = self.starpad_files()
        self.assertEqual({name: (kind, release) for name, (kind, _, release) in files.items()},
                         {'MyGame': ('PACK', build.FIRST_3DS_RELEASE), 'lists': ('LISTS', 0), 'titles': ('TITLES', 0)})
        title, = json.loads(files['titles'][1])['games']
        self.assertEqual((title['platforms'], title['needsRelease']), (['3ds'], build.FIRST_3DS_RELEASE))
        self.assertTrue(all(r['titleId'].startswith('00040000') for r in title['releases']))
        self.assertEqual(json.loads(files['lists'][1])['games'], {})    # the plugin's pop-ups never show it

    def test_a_game_that_only_came_out_on_3ds(self):
        self.make_3ds_only()
        del self.game.info['wiiu']
        build.build([self.game], self.out)
        self.assertEqual(list(self.starpad_files()), ['MyGame', 'lists', 'titles'])

    def test_starpad_shows_the_3ds_pictures_of_a_3ds_game(self):
        self.save('achievements/MYGAME_FIRST_WIN_3ds.png', (48, 48), 'blue')
        self.save('icon_3ds.png', (48, 48), 'red')
        os.remove(self.game.file('achievements', 'MYGAME_FIRST_WIN_wiiu.png'))
        os.remove(self.game.icon('wiiu'))
        self.make_3ds_only()
        build.build([self.game], self.out)
        pack = self.starpad_pack()
        with open(self.game.file('achievements', 'MYGAME_FIRST_WIN_3ds.png'), 'rb') as file:
            self.assertEqual(pack['images/MYGAME_FIRST_WIN.png'], file.read())
        self.assertEqual(len(pack['icon.tga']), 18 + 48 * 48 * 4)
        with open(self.game.file('achievements', 'MYGAME_TOUCH_PRO_wiiu.png'), 'rb') as file:
            self.assertEqual(pack['images/MYGAME_TOUCH_PRO.png'], file.read())      # its own comes first

    def test_a_wii_u_game_never_gets_3ds_pictures(self):
        self.save('achievements/MYGAME_FIRST_WIN_3ds.png', (48, 48), 'blue')
        os.remove(self.game.file('achievements', 'MYGAME_FIRST_WIN_wiiu.png'))
        build.build([self.game], self.out)
        self.assertNotIn('images/MYGAME_FIRST_WIN.png', self.starpad_pack())

    def test_starpad_list(self):
        data = json.loads(self.starpad_pack()['achievements.jsonc'])
        self.assertEqual([a['image'] for a in data['achievements']],
                         ['images/MYGAME_FIRST_WIN.png', 'images/MYGAME_TOUCH_PRO.png', 'images/MYGAME_FIRST_WIN.png'])

    def icons(self, out=None):
        """icons.bin, and each entry as (ID, its picture, its picture while locked or None)."""
        with open(os.path.join(out or self.out, '3ds', 'achievements', 'games', '0004000000000000', 'icons.bin'),
                  'rb') as file:
            data = file.read()
        entries = []
        for i in range(struct.unpack_from('<H', data, 6)[0]):
            id_, unlocked, locked = struct.unpack_from('<32sII', data, 8 + 40 * i)
            entries.append((id_.rstrip(b'\0').decode(), data[unlocked:unlocked + 4608],
                            data[locked:locked + 4608] if locked else None))
        return data, entries

    def test_locked_icons(self):
        data, entries = self.icons()
        self.assertEqual([locked for _, _, locked in entries], [None, None, None])     # the app makes grey ones
        self.save(repo.LOCKED, (48, 48), (255, 0, 0, 255))
        build.build([self.game], self.out)
        data, entries = self.icons()
        self.assertEqual({locked[:2] for _, _, locked in entries}, {struct.pack('<H', 0xF800)})
        self.assertEqual(len(data), 8 + 3 * 40 + 3 * 4608)                           # the game's one, stored once
        self.save('achievements/MYGAME_FIRST_WIN_locked_3ds.png', (48, 48), (0, 255, 0, 255))
        build.build([self.game], self.out)
        data, entries = self.icons()
        own, game_wide = struct.pack('<H', 0x07E0), struct.pack('<H', 0xF800)
        self.assertEqual({id_: locked[:2] for id_, _, locked in entries},
                         {'MYGAME_FIRST_WIN': own, 'MYGAME_TOUCH_PRO': game_wide,
                          'MYGAME_STREETPASS': own})                    # it shares the first one's pictures
        self.assertEqual(len(data), 8 + 3 * 40 + 4 * 4608)

    def import_back(self):
        """The 3DS app's files just built, brought back with tools/import/from_3ds.py into a new folder."""
        games = tempfile.mkdtemp(dir=self.root)
        self.addCleanup(setattr, repo, 'GAMES', repo.GAMES)
        repo.GAMES = games
        argv, sys.argv = sys.argv, ['from_3ds.py', os.path.join(self.out, '3ds', 'achievements', 'games'),
                                    '0004000000000000', 'Back', 'USA', 'CTR-P-XXXE']
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                from_3ds.main()
        finally:
            sys.argv = argv
        return os.path.join(games, 'Back')

    def test_locked_pictures_come_over(self):
        self.save(repo.LOCKED, (48, 48), (255, 0, 0, 255))
        build.build([self.game], self.out)
        back = self.import_back()
        self.assertTrue(os.path.exists(os.path.join(back, repo.LOCKED)))
        self.assertEqual([n for n in os.listdir(os.path.join(back, 'achievements')) if 'locked' in n], [])
        _, before = self.icons()
        again = os.path.join(self.root, 'again')
        build.build([repo.Game(back)], again)
        _, after = self.icons(again)
        self.assertEqual(after, [entry for entry in before if entry[0] != 'MYGAME_TOUCH_PRO'])   # (Wii U only)

    def test_own_locked_pictures_come_over_one_each(self):
        self.save('achievements/MYGAME_FIRST_WIN_locked_3ds.png', (48, 48), (0, 255, 0, 255))
        build.build([self.game], self.out)
        back = self.import_back()
        self.assertFalse(os.path.exists(os.path.join(back, repo.LOCKED)))
        self.assertEqual(sorted(n for n in os.listdir(os.path.join(back, 'achievements')) if 'locked' in n),
                         ['MYGAME_FIRST_WIN_locked_3ds.png', 'MYGAME_STREETPASS_locked_3ds.png'])

    def test_id_too_long_for_the_3ds_pictures(self):
        next(a for a in self.game.achievements if a['id'] == 'MYGAME_TOUCH_PRO').update(
            id='A' * 32, picture='MYGAME_TOUCH_PRO')
        build.build([self.game], self.out)
        data = self.read('3ds', 'achievements', 'games', '0004000000000000', 'icons.bin')
        self.assertEqual(struct.unpack_from('<4sHH', data), (b'A3IC', 1, 2))

    def test_starpad_options(self):
        self.game.list['iconFromGame'] = 'content/a.arc|timg/b.bflim'
        build.build([self.game], self.out)
        data = json.loads(self.starpad_pack()['achievements.jsonc'])
        self.assertEqual(data['iconFromGame'], 'content/a.arc|timg/b.bflim')

    def test_tiers(self):
        self.assertEqual(json.loads(self.read('starhub', 'tiers.json')), {
            'version': 1, 'wiiu': {'MYGAME_FIRST_WIN': 'bronze', 'MYGAME_TOUCH_PRO': 'silver'},
            '3ds': {'MYGAME_FIRST_WIN': 'bronze', 'MYGAME_STREETPASS': 'gold'}})

    def test_leaves_other_folders_alone(self):
        os.remove(os.path.join(self.out, 'index.json'))
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            build.build([self.game], self.out)
        self.assertTrue(os.path.exists(os.path.join(self.out, 'starhub', 'tiers.json')))


if __name__ == '__main__':
    unittest.main()
