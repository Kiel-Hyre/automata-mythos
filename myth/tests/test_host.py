"""The libraries in library/std, and running a program for real, with run.py."""
import os
import re
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import myth
from myth.compiler import check_source, compile_source
from myth.library import LIBRARY
from myth.host import Computer, HostError, LockedComputer
from myth.run import MAX_LINES, Run
from myth.runtime import SOURCE

from .runner import NODE, RunTestCase, olympus

STD = 'SUMMON "std.files"; SUMMON "std.os"; SUMMON "std.string" AS s; SUMMON "std.http"; SUMMON "basics";' \
    'SUMMON "std.time"; SUMMON "std.math" AS math; SUMMON "std.random" AS random; SUMMON "std.list" AS list; SUMMON "std.json" AS json;'


class StringTests(RunTestCase):

    def check(self, *pairs):
        self.assertPrints(STD + olympus(''.join(f'ECHO({value});\n' for value, _ in pairs)),
            *(shown for _, shown in pairs))

    def test_text(self):
        self.check(
            ('s.upper("héllo 1")', 'HÉLLO 1'), ('s.lower("ÀB")', 'àb'), ('s.trim(" \\n a b\\t ")', 'a b'),
            ('s.find("a🔥bcb", "b")', '2'), ('s.find("abc", "d")', '-1'), ('s.find("abc", "")', '0'),
            ('s.contains("abc", "bc")', 'BLESSED'), ('s.contains("abc", "cb")', 'CURSED'),
            ('s.starts("abc", "ab")', 'BLESSED'), ('s.starts("abc", "bc")', 'CURSED'),
            ('s.ends("abc", "bc")', 'BLESSED'), ('s.ends("abc", "ab")', 'CURSED'),
            ('s.replace("a.b.c", ".", "$&")', 'a$&b$&c'), ('s.part("a🔥bcd", 1, 2)', '🔥b'),
            ('s.part("abc", 1, 9223372036854775807) + s.part("abc", 3, 1)', 'bc'),
            ('s.repeat("ab", 3) + s.repeat("ab", 0)', 'ababab'))

    def test_arrays(self):
        self.check(
            ('MEASURE(s.split("a,b,,c", ","))', '4'), ('s.split("a,b", ",")[1]', 'b'),
            ('MEASURE(s.split("", ","))', '1'), ('MEASURE(s.split("", ""))', '0'), ('s.split("a🔥", "")[1]', '🔥'),
            ('s.join(s.split("a b c", " "), "--")', 'a--b--c'), ('s.join(s.split("", ""), ",")', ''))

    def test_mistakes(self):
        for call, message in {
            's.part("abc", 4, 1)': 'There is no place 4 in a text of 3 characters',
            's.part("abc", -1, 1)': 'There is no place -1', 's.part("abc", 0, -1)': "can't have a size of -1",
            's.replace("a", "", "b")': 'the old one is empty', 's.repeat("a", -1)': "can't be repeated -1 times",
            's.repeat("abc", 9223372036854775807)': 'ran out of memory',
        }.items():
            with self.subTest(call):
                self.assertFails(STD + olympus(f'\nECHO({call});'), message, 3)

    def test_the_line_is_the_one_in_your_own_file(self):
        self.assertFails(STD + olympus('ECHO("");\nstd.files.write("a", s.upper("b"));'),
            "std.files.write doesn't work here", 3)
        self.assertFails(STD + olympus('QUEST f = std.files.write;\nf("", "");'), "doesn't work here", 3)
        self.assertFails('SUMMON "io";' + olympus('ECHO(all(""));'), "doesn't work here", 2, file=5, files={
            'io': 'SUMMON "std.files";\nQUEST all(SONG a) REWARD SONG |<| std.files.write(a, a); BESTOW a; |>|'})

    def test_memory(self):
        """What comes from outside is given back too, and never too early."""
        self.assertPrints(STD + olympus('''
            GOLD total; SONG all[];
            CHRONO (GOLD i PAST 1 FUTURE 3000) |<|
              all = std.files.lines(s.repeat("line " + i + "|", 200)); total += MEASURE(all);
              TRIAL (all[199] != "line " + i) |<| ECHO("lost"); |>|
            |>|
            ECHO(total + all[0]);'''.replace('SONG all[];', 'SONG all[] = std.files.lines("");')), '600000line 3000')


class NumberTests(RunTestCase):

    check = StringTests.check

    def test_math(self):
        self.check(
            ('math.floor(2.7) + " " + math.floor(-2.1)', '2 -3'), ('math.ceiling(2.1) + " " + math.ceiling(-2.9)', '3 -2'),
            ('math.round(2.5) + " " + math.round(-2.5) + " " + math.round(0.4)', '3 -3 0'), ('math.root(16)', '4.0'),
            ('math.sin(math.PI / 2)', '1.0'), ('math.cos(0)', '1.0'), ('math.round(math.tan(math.PI / 4) * 1000)', '1000'),
            ('math.degrees(math.asin(1))', '90.0'), ('math.degrees(math.acos(0))', '90.0'), ('math.atan(0)', '0.0'),
            ('math.degrees(math.angle(1, 0))', '90.0'), ('math.log(math.E)', '1.0'), ('math.log10(1000)', '3.0'),
            ('math.degrees(math.radians(45))', '45.0'), ('math.divisor(-12, 18)', '6'), ('math.divisor(0, 5)', '5'),
            ('"" + math.prime(1) + math.prime(2) + math.prime(9) + math.prime(97)', 'CURSEDBLESSEDCURSEDBLESSED'),
            ('math.prime(1000003)', 'BLESSED'))
        for call, message in {'math.root(-1)': 'has no answer', 'math.log(0)': 'Only a number above 0 has a log', 'math.asin(2)': 'has no answer',
                'math.floor(2.0 ^ 70)': 'too big for GOLD'}.items():
            self.assertFails(STD + olympus(f'ECHO({call});'), message, 2)

    def test_random(self):
        self.assertPrints(STD + olympus('''
            GOLD seen[6]; GOLD low; SILVER chance; GOLD coins;
            CHRONO (GOLD i PAST 1 FUTURE 2000) |<|
              GOLD die = random.number(1, 6); seen[die - 1] += 1;
              TRIAL (random.number(-3, -3) != -3) |<| low += 1; |>|
              chance = random.chance(); TRIAL (chance < 0 OR chance >= 1) |<| low += 1; |>|
              TRIAL (random.coin()) |<| coins += 1; |>|
            |>|
            HERMES (GOLD times IN seen) |<| TRIAL (times < 200) |<| low += 1; |>| |>|
            ECHO(low + " " + TOTAL(seen) + " " + (coins > 800 AND coins < 1200));
            GOLD wide = random.number(-9223372036854775807, 9223372036854775807);
            SONG names[] = {"a", "b", "c", "d"}; random.shuffle(names); ECHO(MEASURE(random.pick(names)));
            list.sort(names); ECHO(s.join(names, "") + (wide == wide + 0));'''), '0 2000 BLESSED', '1', 'abcdBLESSED')
        self.assertFails(STD + olympus('ECHO(random.number(2, 1));'), 'There is no number from 2 to 1', 2)
        self.assertFails(STD + olympus('GOLD none[0];\nECHO(random.pick(none));'), 'There is no number from 0 to -1', 3)

    def test_json(self):
        data = r'"{\"a\": {\"b\": [1.5, \"é\", null, {}]}, \"c.d\": 1}"'
        self.check(*((f'json.{call}'.replace('J', data), shown) for call, shown in [
            ('get(J, "a.b.1")', 'é'), ('get(J, "a.b.0")', '1.5'), ('get(J, "a.b")', '[1.5, "é", null, {}]'),
            ('size(J, "a.b")', '4'), ('has(J, "a.b.2")', 'BLESSED'), ('has(J, "a.x.y")', 'CURSED'),
            ('has(J, "a.toString")', 'CURSED'), ('has("[]", "")', 'BLESSED'), (r'quote("a\"b")', r'"a\"b"')]))
        for call, message in {'get("{", "")': 'not JSON, look at character 2', 'get("{}", "a")': 'nothing at "a"', 'size("{}", "")': 'no list at ""'}.items():
            self.assertFails(STD + olympus(f'ECHO(json.{call});'), message, 2)


    def test_dates(self):
        import datetime
        first = datetime.date(1970, 1, 1)
        numbers = [*range(-719162, 2932897, 99991), *range(-800, 800, 37), 2932896, 10956, 11016, 11017, 19782]
        days = [first + datetime.timedelta(n) for n in numbers]
        self.check(*((f'std.time.later("1970-01-01", {n}) + " " + std.time.weekday("{day}") + " " + std.time.days("{day}", "1970-01-01")',
            f'{day} {day:%A} {-n}') for n, day in zip(numbers, days)))
        self.check(('std.time.days("2024-03-01", "2024-02-01 10:00:00")', '-29'))
        for call, message in {'weekday("31-12-2026")': '"31-12-2026" is not a date like 2026-12-31', 'weekday("2026-02-29")': 'not a date',
                'days("", "2026-01-01")': '"" is not a date', 'weekday("0000-01-01")': 'not a date', 'weekday("2026-13-01")': 'not a date',
                'later("2026-01-01", 9223372036854775807)': 'too far away', 'later("0001-01-01", -1)': 'too far away'}.items():
            self.assertFails(STD + olympus(f'ECHO(std.time.{call});'), message, 2)

    def test_encode(self):
        import urllib.parse
        text = 'aZ09-_.~ /é&🔥€%\u07ff\u0800\uffff'
        self.check((f'std.http.encode("{text}")', urllib.parse.quote(text, safe='')))

    def test_exact(self):
        """The same decimals as the ones of Python, but for the last one or two."""
        import math
        values = [n / 7 for n in range(-70, 71, 3)] + [1e-9, 0.5, 1, 100, 12345.678, 999999.5]
        cases = [(name, x) for name in ('sin', 'cos', 'tan', 'atan') for x in values]
        cases += [(name, x) for name in ('asin', 'acos') for x in (-1, -0.99, -0.5, -1e-5, 0, 0.3, 0.7, 1)]
        cases += [(name, x) for name in ('log', 'log10') for x in (1e-300, 0.001, 0.7, 1, 1.5, 2, 12345, 1e300)]
        lines = ''.join(f'ECHO(near(math.{name}({x:.310f}), {getattr(math, name)(x):.330f}));\n' for name, x in cases)
        near = 'QUEST near(SILVER a, SILVER b) REWARD FATE |<| BESTOW ABSOLUTE(a - b) <= ABSOLUTE(b) / 1000000000000000; |>|'
        self.assertPrints(STD + near + olympus(lines), *['BLESSED'] * len(cases))

    def test_letters(self):
        plain = [chr(n) for n in [*range(32, 304), *range(306, 329), *range(330, 383), 902, 904, *range(945, 975),
            *range(1024, 1154), *range(1162, 1216), *range(1232, 1328), *range(7680, 7830), *range(7840, 7936)] if chr(n) not in '"\\ßµŉſĸ']
        text = ''.join(plain)
        self.check((f's.upper("{text}")', text.upper()), (f's.lower("{text}")', ''.join(one.lower() for one in text)))
        self.check(*((f's.code("{chr(n)}") + s.letter({n})', f'{n}{chr(n)}') for n in (65, 127, 128, 2047, 2048, 65535, 65536, 1114111)))
        for call, message in {'s.letter(55296)': 'no character with number 55296', 's.letter(-1)': 'number -1',
                's.letter(1114112)': 'number 1114112', 's.code("")': 'There is no item 0 here'}.items():
            self.assertFails(STD + olympus(f'ECHO({call});'), message, 2)


class ListTests(RunTestCase):

    def test_list(self):
        self.assertPrints(STD + '''
            CHEST Hero |<| SONG name; GOLD hp; |>|
            QUEST hero(SONG name, GOLD hp) REWARD Hero |<| Hero h; h.name = name; h.hp = hp; BESTOW h; |>|
            QUEST weaker(Hero a, Hero b) REWARD FATE |<| BESTOW a.hp < b.hp; |>|
            QUEST nameOf(Hero h) REWARD SONG |<| BESTOW h.name; |>|
            QUEST isEven(GOLD n) REWARD FATE |<| BESTOW n % 2 == 0; |>|
            QUEST text(GOLD n) REWARD SONG |<| BESTOW SONG(n); |>|
            QUEST show(GOLD numbers[]) |<| ECHO(s.join(list.change(numbers, text), " ")); |>|
            ''' + olympus('''
            GOLD n[] = {5, 3, 9, 3, -1, 8}; list.sort(n); show(n); list.reverse(n); show(n);
            show(list.add(n, 7)); show(list.without(n, 0)); show(list.without(n, 5)); show(list.part(n, 1, 2));
            show(list.keep(n, isEven)); ECHO(list.find(n, 3) + " " + list.find(n, 4) + " " + list.contains(n, 9));
            SONG names[] = {"b", "a"}; list.sort(names); ECHO(names[0] + list.find(names, "b"));
            Hero crew[] = {hero("Ajax", 9), hero("Circe", 2), hero("Zeus", 5)}; list.sortBy(crew, weaker);
            ECHO(s.join(list.change(crew, nameOf), ","));
            GOLD none[0]; list.sort(none); list.reverse(none); show(none); show(list.add(none, 1));
            GOLD odd[] = {1, 2, 3}; list.reverse(odd); show(odd);'''),
            '-1 3 3 5 8 9', '9 8 5 3 3 -1', '9 8 5 3 3 -1 7', '8 5 3 3 -1', '9 8 5 3 3', '8 5', '8', '3 -1 BLESSED',
            'a1', 'Circe,Zeus,Ajax', '', '1', '3 2 1')
        self.assertFails(STD + olympus('GOLD n[1]; n = list.without(n, 0); n = list.without(n, 0);'), "can't have a size of -1", 2)

    def test_a_long_list(self):
        self.assertPrints(STD + olympus('''
            GOLD many[20000];
            CHRONO (GOLD i PAST 0 FUTURE 19999) |<| many[i] = i * 7919 % 10007; |>|
            list.sort(many); list.sort(many); GOLD wrong;
            CHRONO (GOLD i PAST 1 FUTURE 19999) |<| TRIAL (many[i] < many[i - 1]) |<| wrong += 1; |>| |>|
            ECHO(wrong);'''), '0')


class LibraryTests(unittest.TestCase):

    def test_what_to_summon(self):
        for body, message in {
            'ECHO(std.files.read(""));': 'Write SUMMON "std.files"; at the top to use std.files.read',
            'ECHO(upper(""));': 'upper is in std/string.myth. Write SUMMON "std.string"; at the top '
                'and write std.string.upper',
            'ECHO(std.file.read(""));': "'std' is a folder. Say which file in it, like std.files",
            'ECHO(name);': "'name' is not declared",
        }.items():
            [error] = check_source(olympus(body)).errors
            self.assertEqual(error.message, message)
        for summon, message in {
            'std': '\'std\' is a folder. Say which file in it, like SUMMON "std.files";',
            'std.fils': "There is no file named 'std/fils.myth'. Did you mean 'std.files'?",
        }.items():
            [error] = check_source(f'SUMMON "{summon}";' + olympus('')).errors
            self.assertEqual(error.message, message)

    def test_names(self):
        for summon in ('"std.os"', '"std/os"', '"std/os.myth"', '"std\\\\os"', '"std.os" AS std'):
            result = check_source(f'SUMMON {summon};' + olympus(
                'ECHO(std.name());' if 'AS' in summon else 'ECHO(std . os.name());'))
            self.assertEqual(result.errors, [], summon)
        [error] = check_source('SUMMON "std.os" AS os;' + olympus('ECHO(std.os.name());')).errors
        self.assertEqual(error.message, 'std/os.myth is called os here, so write os.name')
        [error] = check_source('SUMMON "std.os";' + olympus('GOLD std = 1; ECHO(std + std.os.name());')).errors
        self.assertIn("'std' already stands for a folder", error.message)
        # A file of your own can be in a folder too
        files = {'monsters.sea': 'CHEST Fish |<| GOLD hp = 3; |>| GOLD count; QUEST swim(Fish f) |<| count += 1; |>|'}
        result = check_source('SUMMON "monsters.sea";' + olympus('''
            monsters.sea.Fish f; monsters.sea.swim(f); ECHO(f.hp + monsters.sea.count);'''), files=files)
        self.assertEqual((result.errors, result.warnings), ([], []))
        # And a variable can have the name of a file that isn't in one
        result = check_source('SUMMON "crew";' + olympus('Man crew; ECHO(crew.name + MEN);'),
            files={'crew': 'CHEST Man |<| SONG name; |>| GOLD MEN = 1;'})
        self.assertEqual(result.errors, [])

    def test_a_quest_without_a_block(self):
        [error] = check_source('QUEST f(GOLD n) REWARD GOLD;' + olympus('ECHO(f(1));')).errors
        self.assertEqual(error.message, 'Say what f does in a block after it: |<| ... |>|')

    def test_every_quest_is_there(self):
        result = compile_source(STD + olympus(''))
        self.assertEqual(result.errors, [])
        runner = (Path(myth.__file__).parent / 'runner/mythos.mjs').read_text(encoding='utf-8')
        for file, source in LIBRARY.items():
            for quest in re.findall(r'^QUEST (\w+)\([^|]*?;', source, re.MULTILINE):
                name = file.rpartition('.')[2]
                self.assertTrue(name == 'random' and re.search(rf'\b{quest}\b', runner)
                    or f'func ${file}.{quest} ' in SOURCE or callable(getattr(Computer, f'{name}_{quest}', None)), (file, quest))


class ComputerTests(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / 'inside'
        self.folder.mkdir()
        (self.folder.parent / 'secret.txt').write_text('secret')

    def both(self):
        return Computer(self.folder), LockedComputer(self.folder)

    def test_files(self):
        for computer in self.both():
            do = computer.call
            do('std.files.write', ['a/b.txt', 'één\ntwo\n'])
            do('std.files.append', ['a/b.txt', 'three'])
            do('std.files.append', ['new.txt', ''])
            self.assertEqual((self.folder / 'a/b.txt').read_bytes(), 'één\ntwo\nthree'.encode())
            self.assertEqual((do('std.files.list', ['']), do('std.files.list', ['a'])), (['a/', 'new.txt'], ['b.txt']))
            self.assertEqual([do('std.files.exists', [name]) for name in ('a', 'a/b.txt', 'b.txt')], [True, True, False])
            do('std.files.remove', ['a/b.txt'])
            self.assertFalse(do('std.files.exists', ['a/b.txt']))
            (self.folder / 'windows.txt').write_bytes(b'\xef\xbb\xbfa\r\nb')
            self.assertEqual(do('std.files.read', ['windows.txt']), 'a\nb')
            do('std.files.remove', ['windows.txt'])

    def test_mistakes_with_files(self):
        (self.folder / 'photo.png').write_bytes(b'\x89PNG\xff')
        (self.folder / 'folder').mkdir()
        for computer in self.both():
            for name, values, message in [
                ('read', ['no.txt'], 'There is no file or folder "no.txt"'), ('read', [''], 'is empty'),
                ('read', ['photo.png'], '"photo.png" is not a text file'), ('read', ['folder'], 'can\'t be read'),
                ('remove', ['folder'], 'is a folder'), ('remove', ['no.txt'], 'There is no file'),
                ('list', ['no'], 'There is no file or folder'), ('write', ['folder', ''], "can't be written"),
            ]:
                with self.subTest(name=name, values=values), self.assertRaises(HostError) as caught:
                    computer.call(f'std.files.{name}', values)
                if values == [''] and isinstance(computer, LockedComputer):
                    message = "can't be used here"
                self.assertIn(message, str(caught.exception))

    def test_a_locked_computer_only_has_its_own_folder(self):
        computer = LockedComputer(self.folder)
        outside = self.folder.parent / 'secret.txt'
        for path in ('../secret.txt', '..', 'a/../../secret.txt', '..\\secret.txt', str(outside), outside.as_posix(),
                '/etc/passwd', 'C:/Windows', 'C:secret.txt', '//server/share', './../secret.txt', '...', 'a/./b',
                'con', 'NUL.txt', 'a:b', 'a.txt ', 'a.', '~', '.env', 'a\0b', 'a\nb', 'a//b', '/'.join('abcdef'), 'a' * 61):
            for name, values in {'read': [path], 'write': [path, 'x'], 'append': [path, 'x'], 'exists': [path],
                    'remove': [path], 'list': [path]}.items():
                with self.subTest(path=path, name=name), self.assertRaises(HostError) as caught:
                    computer.call(f'std.files.{name}', values)
                self.assertIn("can't be used here", str(caught.exception))
        self.assertEqual(outside.read_text(), 'secret')
        self.assertEqual(os.listdir(self.folder), [])

    def test_a_locked_computer_has_limits(self):
        computer = LockedComputer(self.folder)
        half = 'x' * 500_000
        computer.call('std.files.write', ['a', half])
        computer.call('std.files.write', ['b', half])
        computer.call('std.files.write', ['b', half])  # in its place, so no bigger
        for name in ('write', 'append'):
            with self.assertRaisesRegex(HostError, 'only room for 50 files here, and 1,000,000 bytes'):
                computer.call(f'std.files.{name}', ['a' if name == 'append' else 'c', 'y'])
        computer.call('std.files.remove', ['b'])
        for i in range(49):
            computer.call('std.files.write', [f'{i}', ''])
        with self.assertRaisesRegex(HostError, 'only room'):
            computer.call('std.files.write', ['one more', ''])
        with self.assertRaisesRegex(HostError, '5000 milliseconds at most'):
            computer.call('std.time.sleep', ['5001'])
        for name, values in {'get': ['http://localhost'], 'post': ['http://localhost', ''], 'status': ['http://localhost']}.items():
            with self.assertRaisesRegex(HostError, 'std.http is turned off here'):
                computer.call(f'std.http.{name}', values)

    def test_time(self):
        for computer in self.both():
            before = computer.call('std.time.clock', [])
            computer.call('std.time.sleep', ['30'])
            computer.call('std.time.sleep', ['-1'])
            self.assertGreaterEqual(computer.call('std.time.clock', []) - before, 29)
            self.assertRegex(computer.call('std.time.now', []), r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$')
            self.assertIn(computer.call('std.os.name', []), ('windows', 'macos', 'linux'))

    def test_the_computer(self):
        yours, locked = self.both()
        self.assertEqual(Path(yours.call('std.os.folder', [])), self.folder.resolve())
        self.assertEqual(locked.call('std.os.folder', []), '/')
        with patch.dict(os.environ, {'MYTH_TEST': 'x'}):
            self.assertEqual([yours.call('std.os.variable', [name]) for name in ('MYTH_TEST', 'MYTH_NONE')], ['x', ''])
            with self.assertRaisesRegex(HostError, "can't be read here"):
                locked.call('std.os.variable', ['MYTH_TEST'])


class Answers(BaseHTTPRequestHandler):

    def do_GET(self):
        size = int(self.headers.get('Content-Length', 0))
        said = self.rfile.read(size).decode()
        self.send_response(404 if self.path == '/no' else 200)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.end_headers()
        self.wfile.write(f'{self.command} {self.headers.get("Content-Type")} {said} é'.encode())

    do_POST = do_GET

    def log_message(self, *args):
        pass


class HttpTests(unittest.TestCase):

    def test_http(self):
        server = HTTPServer(('127.0.0.1', 0), Answers)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        address, do = f'http://127.0.0.1:{server.server_port}', Computer().call
        self.assertEqual(do('std.http.get', [address]), 'GET None  é')
        self.assertEqual(do('std.http.post', [address, 'ü']), 'POST text/plain; charset=utf-8 ü é')
        self.assertEqual(do('std.http.post', [address, ' {"a": 1}']), 'POST application/json  {"a": 1} é')
        self.assertEqual([do('std.http.status', [address + path]) for path in ('', '/no')], [200, 404])
        with self.assertRaisesRegex(HostError, 'answered with error 404, Not Found'):
            do('std.http.get', [address + '/no'])
        for wrong in ('file:///etc/passwd', 'notes.txt', 'ftp://a', ''):
            with self.assertRaisesRegex(HostError, 'An address starts with https://'):
                do('std.http.get', [wrong])
        with self.assertRaisesRegex(HostError, "can't be asked"):
            do('std.http.get', ['http://a b'])

    def test_nobody_there(self):
        server = HTTPServer(('127.0.0.1', 0), Answers)
        address = f'http://127.0.0.1:{server.server_port}'
        server.server_close()
        self.assertEqual(Computer().call('std.http.status', [address]), 0)
        with patch.object(Computer, 'http', return_value=(0, 'refused')):
            with self.assertRaisesRegex(HostError, r'No answer from a \(refused\)'):
                Computer().call('std.http.get', ['a'])


@unittest.skipUnless(NODE, 'Node.js is needed to run compiled programs')
class RunTests(unittest.TestCase):

    def run_it(self, body, *answers, seconds=None):
        result = compile_source(STD + olympus(body))
        self.assertEqual(result.errors, [])
        answers, found = list(answers), []
        with tempfile.TemporaryDirectory() as folder:
            computer = LockedComputer(folder) if seconds else Computer(folder)
            run = Run(result.wasm, computer, seconds)
            for event in run.events():
                found.append(event)
                if event['type'] == 'offer':
                    run.answer(answers.pop(0))
            self.files = {path.name: path.read_text(encoding='utf-8') for path in Path(folder).iterdir()}
        self.assertIsNotNone(run.process.poll())
        return found

    def test_a_program(self):
        body = '''
            SONG who; OFFER(who); std.files.write("who.txt", who + "\\n🔥");
            HERMES (SONG line IN std.files.lines("who.txt")) |<| ECHO(line); |>|
            GOLD start = std.time.clock(); std.time.sleep(20); ECHO(std.time.clock() - start >= 20);
            ECHO(s.join(std.files.list(""), ",") + std.files.exists("nope"));'''
        for seconds in (None, 10):
            self.assertEqual(self.run_it(body, 'Zoë "\\', seconds=seconds), [
                {'type': 'offer'}, *({'type': 'echo', 'text': text}
                    for text in ('Zoë "\\', '🔥', 'BLESSED', 'who.txtCURSED')), {'type': 'done'}])
            self.assertEqual(self.files, {'who.txt': 'Zoë "\\\n🔥'})

    def test_a_program_that_fails(self):
        self.assertEqual(self.run_it('\nECHO(std.files.read("a.txt"));'), [{'type': 'failed', 'file': 0,
            'line': 3, 'char_line': 6, 'message': 'There is no file or folder "a.txt"'}])
        self.assertEqual(self.run_it('GOLD n;\nECHO(1 / n);')[0]['line'], 3)

    def test_limits(self):
        [event] = self.run_it('PROPHECY (BLESSED) |<| GOLD _x = 1; |>|', seconds=1)
        self.assertEqual(event['message'], 'Stopped after 1 second. Does a loop never end?')
        events = self.run_it('PROPHECY (BLESSED) |<| ECHO("x"); |>|', seconds=20)
        self.assertEqual((len(events), events[-1]['message']),
            (MAX_LINES + 1, f'Stopped after {MAX_LINES} lines. Does a loop never end?'))

    def test_a_big_file(self):
        self.assertEqual(self.run_it('''
            std.files.write("big", s.repeat("0123456789", 90000));
            ECHO(MEASURE(std.files.read("big")));''', seconds=20)[0]['text'], '900000')

    def test_a_program_that_is_stopped(self):
        result = compile_source(olympus('SONG x; OFFER(x);'))
        run = Run(result.wasm)
        events = run.events()
        self.assertEqual(next(events), {'type': 'offer'})
        events.close()
        self.assertIsNotNone(run.process.poll())
        run.answer('too late')

    def test_node_can_not_reach_anything_when_locked(self):
        """The program can't ask for it, and if it could Node would say no."""
        result = compile_source(olympus('SONG x; OFFER(x);'))
        run = Run(result.wasm, LockedComputer('.'), 10)
        self.assertIn('--permission', run.process.args)
        self.assertNotIn('--allow-fs-write', ' '.join(run.process.args))
        run.stop()
