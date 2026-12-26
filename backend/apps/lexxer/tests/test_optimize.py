from unittest.mock import patch

from backend.apps.lexxer.generate.myth import compiler
from backend.apps.lexxer.generate.myth.compiler import compile_source
from backend.apps.lexxer.generate.myth.optimize import calculate

from .runner import RunTestCase, olympus


class OptimizeTests(RunTestCase):

    def assertBecomes(self, body, *expected, before='', detail=None):
        """OLYMPUS becomes only these instructions."""
        result = compile_source(before + olympus(body))
        self.assertEqual(result.errors, [])
        main = result.wat.split('\n  (func $main')[1].split('\n  )')[0].splitlines()[1:]
        self.assertEqual([line.strip() for line in main if '(local' not in line], list(expected))
        if detail:
            self.assertEqual(result.steps[4 - ('SUMMON' not in before)].detail, detail)

    def assertSame(self, source, *inputs):
        """The program does the same as without the optimizer."""
        better = self.run_program(source, *inputs)
        with patch.object(compiler, 'optimize', lambda tree: ''):
            self.assertEqual(better, self.run_program(source, *inputs))
        return better

    def test_a_held_quest_stays(self):
        source = 'QUEST a() |<| ECHO("a"); |>| QUEST b() |<| ECHO("b"); |>| QUEST unused() |<| ECHO("c"); |>|' \
            'CHEST Box |<| QUEST go = a; |>|' + olympus('Box box; box.go(); QUEST f = b; f();')
        self.assertEqual(self.assertSame(source)['output'], ['a', 'b'])
        wat = compile_source(source).wat
        self.assertIn('(table 3 funcref)', wat)
        self.assertNotIn('$unused', wat)
        self.assertNotIn('funcref', compile_source(olympus('ECHO(1);')).wat)

    def test_values_that_are_known(self):
        for value, known in [
            ('2 * 3', 6), ('(1 + 2) * -4', -12), ('-7 / 2', -3), ('-7 % 3', -1), ('7 % -3', 1),
            ('2 ^ 62', 2 ** 62), ('(-1) ^ 999999999999', -1), ('MEASURE("ñ🔥")', 2),
            ('GOLD(-2.9)', -2), ('GOLD(2.0 * 4)', 8), ('X * X', 25), ('LOCAL + 1', 8),
            ('-9223372036854775807 - 1', -2 ** 63),
        ]:
            with self.subTest(value):
                self.assertBecomes(f'PANDORA GOLD LOCAL = X + 2; GOLD a = {value};',
                    f'i64.const {known}', 'local.set $a_0',
                    before='SUMMON "basics"; PANDORA GOLD X = 5;')
        for value, known in [
            ('1 < 2', 1), ('"a" > "B" AND NOT CURSED', 1), ('"é" < "z"', 0), ('1.5 >= 2', 0),
            ('CURSED AND 1 / 0 == 1', 0), ('BLESSED OR 1 / 0 == 1', 1), ('"" != ""', 0),
        ]:
            with self.subTest(value):
                self.assertBecomes(f'FATE a = {value};', f'i32.const {known}', 'local.set $a_0')
        self.assertBecomes('ECHO("Hi " + NAME + 1 + BLESSED);', 'i32.const 96', 'call $echo',
            before='PANDORA SONG NAME = "Io";', detail='6 values worked out')

    def test_what_goes_wrong_still_does(self):
        for value in ['1 / 0', '1 % 0', '9223372036854775807 + 1', '-(-9223372036854775807 - 1)',
                '2 ^ 64', '3 ^ 41', '2 ^ -1', '10 ^ 99999999', '1.0 / 0', '1.5 % 0',
                '(-9223372036854775807 - 1) / -1', 'GOLD(9.9 * 10.0 ^ 30)', 'GOLD("x")']:
            with self.subTest(value):
                answer = self.assertSame(olympus(f'ECHO("a");\nECHO({value});'))
                self.assertEqual((answer['output'], answer['line']), (['a'], 3))
        self.assertFails(olympus('CHRONO (GOLD i PAST 1 FUTURE 2 DAY 1 - 1) |<| ECHO(i); |>|'),
            'DAY is too small', 2)

    def test_numbers_are_the_same(self):
        numbers = ['0', '1', '-1', '7', '-7', '64', '9223372036854775807', '0.5', '-2.25', '-3.0',
            '9007199254740993', '1234567890123456.75']
        works, fails = [], []
        for a in numbers:
            for b in numbers:
                is_silver = '.' in a + b
                values = (float(a), float(b)) if is_silver else (int(a), int(b))
                for op in ('+', '-', '*', '/', '%', '==', '<', '>='):
                    known = calculate(op, *values) is not None
                    (works if known else fails).append(f'ECHO(({a}) {op} ({b}));')
        answer = self.assertSame(olympus('\n'.join(works)))
        self.assertEqual(len(answer['output']), len(works))
        for line in fails:
            self.assertIsNotNone(self.assertSame(olympus(line))['error'])

    def test_code_that_never_runs(self):
        self.assertBecomes('TRIAL (CURSED) |<| ECHO("a"); |>| VERDICT |<| GOLD a = 1; |>|',
            'i64.const 1', 'local.set $a_0', detail='1 statement that can never run left out')
        self.assertBecomes('PROPHECY (1 > 2) |<| ECHO("a"); |>|')
        source = '''
            QUEST f(GOLD x) REWARD GOLD |<|
              TRIAL (x > 5) |<| BESTOW 1; |>|
              RETRIAL (BLESSED) |<| BESTOW 2; |>|
              VERDICT |<| ECHO("a"); BESTOW 3; |>|
            |>|
            QUEST g() REWARD GOLD |<|
              TRIAL (BLESSED) |<| BESTOW 4; |>|
              ECHO("b");
              BESTOW 5;
            |>|
            QUEST h() |<| h(); |>|
            ''' + olympus('''
            ECHO(f(6) + f(5) + g());
            PROPHECY (BLESSED) |<| TRIAL (NOT CURSED) |<| STOP; |>| ECHO("c"); |>|
            ''')
        self.assertEqual(self.assertSame(source)['output'], ['7'])
        self.assertEqual(compile_source(source).steps[3].detail,
            '1 value worked out, 5 statements that can never run left out, 1 unused QUEST left out')

    def test_only_what_is_used(self):
        result = compile_source(olympus('ECHO("a");'))
        self.assertLess(len(result.wasm), 500)
        self.assertNotIn('$pow', result.wat)
        result = compile_source(olympus('ECHO(ROUND(ROOT(16)));', 'basics'))
        self.assertEqual(result.wat.count('(func $quest_'), 2)
        self.assertPrints('''
            CHEST Box |<| GOLD size = first(); |>|
            QUEST first() REWARD GOLD |<| BESTOW second() + 1; |>|
            QUEST second() REWARD GOLD |<| BESTOW LATE; |>|
            GOLD early = second();
            PANDORA GOLD LATE = 5;
            ''' + olympus('Box box; ECHO(box.size + " " + early);'), '6 5')
