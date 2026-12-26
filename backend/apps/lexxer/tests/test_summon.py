from backend.apps.lexxer.generate.myth.compiler import check_source, compile_source
from backend.apps.lexxer.generate.myth.library import LIBRARY, NATIVE

from .runner import RunTestCase, olympus

HEROES = '''\
SUMMON "weapons";
PANDORA GOLD START = MIGHT * 10;
CHEST Hero |<|
  GOLD hp = START;
  Weapon weapon;
|>|
QUEST hurt(Hero hero, GOLD times) |<|
  hero.hp = hero.hp / times;
|>|
'''
WEAPONS = '''\
PANDORA GOLD MIGHT = 5;
CHEST Weapon |<| SONG name = "bow" + 1 / (MIGHT - 5 + zero()); |>|
QUEST zero() REWARD GOLD |<| BESTOW 1; |>|
OLYMPUS |<| ECHO("only when this is the main file"); |>|
'''
FILES = {'heroes': HEROES, 'weapons': WEAPONS, 'other': 'GOLD unrelated = 1 / 0;'}


class SummonTests(RunTestCase):

    def assertErrors(self, source, *expected, files=FILES):
        """Each error is (file, line, part of the message)."""
        errors = compile_source(source, 'main', files).errors
        self.assertEqual([(e.file, e.line) for e in errors], [e[:2] for e in expected], errors)
        for error, (_, _, message) in zip(errors, expected):
            self.assertIn(message, error.message)

    def test_everything_from_another_file(self):
        self.assertPrints(olympus('''
            Hero hero;
            hurt(hero, 2);
            ECHO(hero.hp + " " + hero.weapon.name + " " + START);
            ''', 'heroes'), '25 bow1 50', files=FILES)
        self.assertPrints(olympus('ECHO(MIGHT);', 'weapons.myth'), '5', files=FILES)

    def test_steps(self):
        result = compile_source(olympus('ECHO(START);', 'heroes'), 'quest', FILES)
        self.assertEqual([(step.name, step.success) for step in result.steps], [
            ('Lexer', True), ('Summoner', True), ('Parser', True), ('Checker', True),
            ('Optimizer', True), ('Code generator', True)])
        self.assertEqual(result.steps[1].detail, 'brought in weapons.myth, heroes.myth')
        self.assertEqual(result.files, ['quest', 'weapons', 'heroes'])

    def test_errors_while_running_name_the_file(self):
        self.assertFails(olympus('Hero hero;\nhurt(hero, 0);', 'heroes'),
            "Can't divide by zero", 8, files=FILES, file=2)
        self.assertFails(olympus('Hero hero;\nhurt(NONE, 1);', 'heroes'),
            'This CHEST is NONE', 8, files=FILES, file=2)
        self.assertFails(olympus('Hero hero;\nECHO(1 / hero.hp / 0);', 'heroes'),
            "Can't divide by zero", 3, files=FILES)
        broken = {**FILES, 'weapons': WEAPONS.replace('BESTOW 1', 'BESTOW 0')}
        self.assertFails(olympus('Hero hero;', 'heroes'),
            "Can't divide by zero", 2, files=broken, file=1)

    def test_files_that_cannot_be_used(self):
        self.assertErrors(olympus('', 'heros'),
            ('main', 1, "no file named 'heros.myth'. Did you mean 'heroes'?"))
        self.assertErrors(olympus('', 'main'), ('main', 1, "can't SUMMON itself"))
        self.assertErrors(olympus('', 'a'), ('b', 2, 'a.myth and b.myth need each other'),
            files={'a': 'SUMMON "b";', 'b': '\nSUMMON "a";'})
        self.assertErrors(olympus('', 'a'), ('a', 2, 'Character not found'), ('b', 1, 'quotation'),
            files={'a': 'SUMMON "b";\n@', 'b': 'SONG s = "'})
        self.assertErrors(olympus('GOLD x', 'a'), ('a', 1, "Missing ';'"), ('main', 2, "Missing ';'"),
            files={'a': 'GOLD b'})
        self.assertErrors(olympus('x = 1;', 'a'), ('a', 1, 'needs GOLD but got SONG'),
            ('main', 2, "'x' is not declared"), files={'a': 'GOLD b = "";'})
        self.assertErrors('OLYMPUS |<| SUMMON "a"; |>|', ('main', 1, 'must be written before OLYMPUS'))
        self.assertErrors('SUMMON heroes;' + olympus(''), ('main', 1, 'like SUMMON "basics";'))
        self.assertErrors('SUMMON "heroes";', ('main', 1, 'needs an OLYMPUS'))

    def test_only_what_a_file_summons_itself(self):
        self.assertErrors(olympus('ECHO(MIGHT);\nWeapon w;\nECHO(zero());', 'heroes'),
            ('main', 2, 'MIGHT\' is in weapons.myth. Write SUMMON "weapons"; at the top'),
            ('main', 3, "'Weapon' is in weapons.myth"), ('main', 4, "'zero' is in weapons.myth"))
        self.assertErrors('SUMMON "a"; GOLD secret;\n' + olympus('ECHO(peek());'),
            ('a', 1, "'secret' is in main.myth, which needs this file itself"),
            files={'a': 'QUEST peek() REWARD GOLD |<| BESTOW secret; |>|'})

    def test_every_file_has_its_own_names(self):
        files = {
            'lions': '''
                CHEST Beast |<| SONG name = "lion"; GOLD cubs[2]; |>|
                GOLD total = 1;
                QUEST show(Beast b) |<| total += 1; ECHO(b.name + " " + total); |>|
                QUEST lion() REWARD Beast |<| Beast all[2]; BESTOW all[1]; |>|
                QUEST roar() |<| show(lion()); |>|
                ''',
            'snakes': '''
                CHEST Beast |<| GOLD length = 3; SONG kind = "snake"; |>|
                GOLD total = 100;
                QUEST show(Beast b, GOLD times) |<| total += times; ECHO(b.kind + " " + b.length + " " + total); |>|
                QUEST hiss() |<| Beast nest[1]; Beast many[1][1]; show(nest[0], 5); show(GEMINI(many[0][0]), 5); |>|
                '''}
        self.assertPrints('SUMMON "lions"; SUMMON "snakes";' + olympus('roar(); hiss(); roar(); ECHO(lion().name);'),
            'lion 2', 'snake 3 105', 'snake 3 110', 'lion 3', 'lion', files=files)
        # Its own name goes before the one from another file
        self.assertPrints('''
            SUMMON "lions"; GOLD total = 7; QUEST show(GOLD n) |<| ECHO(n + total); |>|
            ''' + olympus('show(1); roar(); ECHO(total);'), '8', 'lion 2', '7', files=files)
        self.assertPrints('SUMMON "basics"; QUEST LEAST(GOLD a) REWARD GOLD |<| BESTOW a * 2; |>|'
            + olympus('ECHO(LEAST(4)); ECHO(GREATEST(1, 2));'), '8', '2')

    def test_a_name_that_could_mean_two_things(self):
        files = {
            'a': 'CHEST Hero |<| GOLD hp; |>| GOLD total; QUEST hit(Hero h) |<| h.hp -= total; |>| QUEST one() |<| |>|',
            'b': 'CHEST Hero |<| GOLD hp; |>| GOLD total; QUEST hit() |<| |>| GOLD one;'
                 'QUEST make() REWARD Hero |<| Hero h; BESTOW h; |>| QUEST LEAST() |<| |>|',
            'c': 'SUMMON "a"; QUEST start() |<| Hero h; hit(h); |>|'}
        both = "is in a.myth and in b.myth, so it could mean both. Give one of the files a short name, " \
            'like SUMMON "a" AS a; and write a.'
        two = 'SUMMON "a"; SUMMON "b";'
        self.assertErrors(two + olympus('make();'), files=files)
        self.assertErrors(two + olympus('hit();\nECHO(total);\nHero h; h.hp = "";\none();'),
            ('main', 2, "'hit' " + both + 'hit'), ('main', 3, "'total' " + both + 'total'),
            ('main', 4, "'Hero' " + both + 'Hero'), ('main', 5, "'one' " + both + 'one'), files=files)
        # What that message says to do has to work
        self.assertErrors('SUMMON "a" AS a; SUMMON "b";' + olympus('hit(); a.hit(NONE); a.one(); Hero h; h.hp = a.total;'),
            files=files)
        self.assertErrors('SUMMON "c"; SUMMON "b";' + olympus('start(); hit();'), files=files)
        self.assertErrors('SUMMON "basics"; SUMMON "b";' + olympus('ECHO(LEAST(1, 2));'),
            ('main', 2, "'LEAST' is in b.myth and in basics.myth"), files=files)
        self.assertErrors('SUMMON "a";\nSUMMON "b";\nQUEST hit() |<| Hero h; |>|' + olympus('hit();'),
            ('main', 3, "'Hero' " + both), files=files)
        # Two types with one name are still two types
        self.assertErrors('SUMMON "b"; CHEST Hero |<| |>|\nQUEST go(Hero hero) |<| |>|' + olympus('go(make());'),
            ('main', 3, "'hero' of go needs Hero (main.myth) but got Hero (b.myth)"), files=files)

    def test_a_short_name(self):
        self.assertPrints(olympus('''
            h.Hero hero;
            h.Hero both[] = {hero, hero};
            h.hurt(both[1], 2);
            ECHO(hero.hp + " " + w.MIGHT + h.START);
            QUEST hurt = h.hurt;
            hurt(hero, 5);
            ECHO(hero.hp);''').replace('OLYMPUS', 'SUMMON "heroes" AS h; SUMMON "weapons.myth" AS w; OLYMPUS'),
            '25 550', '5', files=FILES)
        self.assertPrints('''SUMMON "basics" AS b; SUMMON "heroes" AS h;
            QUEST best(h.Hero a, GOLD list[]) REWARD h.Hero |<| a.hp = b.GREATEST(b.TOTAL(list), 1); BESTOW a; |>|
            h.Hero first; CHEST Team |<| h.Hero one; QUEST<h.Hero> choose = best; |>|''' + olympus('''
            GOLD list[] = {3, 1, 2}; b.SORT(list); Team t; ECHO(t.choose(first, list).hp + b.MEASURE("abc") + list[0]);
            HERMES (h.Hero hero IN {first}[0]) |<| |>|''').replace(
            'HERMES (h.Hero hero IN {first}[0]) |<| |>|', ''), '10', files=FILES)

    def test_generics_from_another_file(self):
        files = {'box': 'GOLD opened; QUEST open<T>(T x) REWARD T |<| opened += 1;\nECHO(opened + kind(x)); BESTOW x; |>|'
            'QUEST kind<T>(T x) REWARD SONG |<| BESTOW ORACLE(x); |>|', 'heroes': 'CHEST Hero |<| GOLD hp = 5; |>|'}
        self.assertPrints('SUMMON "box" AS b; SUMMON "heroes";' + olympus(
            'Hero h; ECHO(b.open(h).hp + b.open(7)); b.open("");'), '1Hero', '2GOLD', '12', '3SONG', files=files)
        self.assertErrors('SUMMON "box";' + olympus('GOLD a[2];\nopen(a);\nkind(1);'), files=files)
        broken = {'box': files['box'].replace('opened + kind(x)', 'x')}
        self.assertErrors('SUMMON "box";' + olympus('open(1);\nGOLD a[2];\nopen(a);'),
            ('box', 2, "ECHO can't show an array (GOLD[]). Show its parts one by one (T is GOLD[] here, "
                'because of line 4 in main.myth)'), files=broken)

    def test_mistakes_with_a_short_name(self):
        short = 'SUMMON "heroes" AS h;'
        for body, *expected in [
            ('hurt(NONE, 1);\nHero x;\nECHO(START);', ('main', 2, "'hurt' is in heroes.myth, so write h.hurt"),
                ('main', 3, 'so write h.Hero'), ('main', 4, 'so write h.START')),
            ('h.hurtt(NONE, 1);\nh.Heroo x;', ('main', 2, "There is no 'hurtt' in heroes.myth. Did you mean 'hurt'?"),
                ('main', 3, "There is no 'Heroo' in heroes.myth. Did you mean 'Hero'?")),
            ('ECHO(h.MIGHT);', ('main', 2, "There is no 'MIGHT' in heroes.myth")),
            ('GOLD h;', ('main', 2, "'h' already stands for heroes.myth")),
            ('ECHO(h);', ('main', 2, "'h' stands for the file heroes.myth")),
            ('GOLD h.x = 1;', ('main', 2, "can't have a dot in it")),
            ('h.START = 1;', ('main', 2, "'h.START' is a PANDORA")),
        ]:
            with self.subTest(body):
                self.assertErrors(short + olympus(body), *expected)
        self.assertErrors(short + '\nSUMMON "weapons" AS h;' + olympus(''),
            ('main', 2, "'h' already stands for heroes.myth"))
        self.assertErrors(short + '\nQUEST h() |<| |>|' + olympus(''),
            ('main', 2, "'h' already stands for heroes.myth"))
        # One file can be there in both ways, and a field can have any name
        self.assertErrors(short + 'SUMMON "heroes"; CHEST P |<| Hero h; |>|' + olympus('P p; p.h.hp = h.START + START;'))

    def test_names_that_are_taken(self):
        self.assertErrors('GOLD hero;\nQUEST hero() |<| |>|\nCHEST hero |<| |>|' + olympus(''),
            ('main', 2, "'hero' is already declared on line 1"), ('main', 3, "'hero' is already declared on line 1"))
        self.assertErrors(olympus('Hero(1);', 'heroes'), ('main', 2, "'Hero' is not a QUEST"))

    def test_warnings(self):
        def warnings(source, name='main'):
            return [(w.file, w.line, w.message) for w in check_source(source, name, FILES).warnings]

        self.assertEqual(warnings(HEROES, 'heroes'), [])
        self.assertEqual(warnings('QUEST f(GOLD a) |<| |>|'), [('main', 1, "'a' is never used")])
        self.assertEqual(warnings(olympus('GOLD START = 1; ECHO(START);', 'heroes')), [
            ('main', 1, 'Nothing from heroes.myth is used'),
            ('main', 2, "'START' hides the one in heroes.myth. Give one of them another name")])
        self.assertEqual(warnings(olympus('GOLD MIGHT = START; ECHO(MIGHT);', 'heroes')), [])
        self.assertEqual(warnings('''SUMMON "heroes"; SUMMON "basics"; QUEST hurt() |<| ECHO(START); |>|
            QUEST zero() |<| |>| QUEST SORT() |<| zero(); ECHO(LEAST(1, 2)); |>|''' + olympus('hurt(); SORT();')), [
            ('main', 1, "'hurt' hides the one in heroes.myth. Give one of them another name"),
            ('main', 2, "'SORT' hides the one in basics.myth. Give one of them another name")])
        self.assertEqual(warnings('SUMMON "heroes"; SUMMON "heroes";' + olympus('ECHO(START);')),
            [('main', 1, 'heroes.myth is already summoned')])
        self.assertEqual(warnings('SUMMON "heroes" AS h;' + olympus('GOLD START = 1; ECHO(START);')),
            [('main', 1, 'Nothing from heroes.myth is used')])
        self.assertEqual(warnings('SUMMON "heroes" AS h;' + olympus('ECHO(h.START);')), [])


class BasicsTests(RunTestCase):

    def check(self, *pairs, before=''):
        self.assertPrints(
            olympus(before + ''.join(f'ECHO({value});\n' for value, _ in pairs), 'basics'),
            *(shown for _, shown in pairs))

    def test_the_library_is_tidy(self):
        from backend.apps.lexxer.generate.myth.compiler import format_source
        for name, source in LIBRARY.items():
            self.assertEqual(format_source(source), (source, []))
            result = check_source(source, name)
            self.assertEqual((result.errors, result.warnings), ([], []))

    def test_numbers(self):
        self.check(
            ('LEAST(2, 1)', '1'), ('LEAST(1, 2)', '1'), ('LEAST(-1, 0.5)', '-1.0'),
            ('GREATEST(2, 1)', '2'), ('GREATEST(LEAST(5, 9), LEAST(7, 6))', '6'),
            ('GREATEST(1.5, 2)', '2.0'), ('ABSOLUTE(-5)', '5'), ('ABSOLUTE(5)', '5'),
            ('ABSOLUTE(-0.5)', '0.5'), ('ROUND(2.5)', '3'), ('ROUND(-2.5)', '-3'),
            ('ROUND(2.4)', '2'), ('ROUND(7)', '7'), ('ROOT(2)', '1.41421'))
        self.assertFails(olympus('ECHO(ABSOLUTE(-9223372036854775807 - 1));', 'basics'),
            'too big for GOLD', 2)
        self.assertFails(olympus('ECHO(ROOT(-1));', 'basics'), 'has no answer', 23, file=1)

    def test_songs_and_arrays(self):
        self.check(
            ('MEASURE("héllo ñ 🔥")', '9'), ('MEASURE("")', '0'), ('MEASURE(numbers)', '5'),
            ('TOTAL(numbers)', '13'), ('FIND(numbers, 3)', '0'), ('FIND(numbers, 4)', '-1'),
            ('REPEAT("ab", 3) + REPEAT("x", 0)', 'ababab'),
            before='GOLD numbers[] = {3, -1, 9, 0, 2}; GOLD none[0]; SORT(none);\n')
        self.assertPrints(olympus('''
            GOLD numbers[] = {3, -1, 9, 0, 2, 9}; SONG line;
            SORT(numbers);
            HERMES (GOLD n IN numbers) |<| line += n + " "; |>|
            ECHO(line);
            ''', 'basics'), '-1 0 2 3 9 9 ')

    def test_wrong_values(self):
        for call, message in [
            ('MEASURE(5)', 'MEASURE takes a SONG or an array, not GOLD'),
            ('MEASURE()', 'MEASURE takes 1 value but got 0'),
            ('LEAST(1, "a")', 'LEAST takes GOLD or SILVER, not SONG'),
            ('LEAST(1)', 'LEAST takes 2 values but got 1'),
            ('measure("a")', "no QUEST named 'measure'. Did you mean 'MEASURE'?"),
        ]:
            with self.subTest(call):
                [error] = compile_source(olympus(f'ECHO({call});', 'basics')).errors
                self.assertIn(message, error.message)
        for name in [*NATIVE, 'SORT']:
            [error] = compile_source(olympus(f'{name}(1);')).errors
            self.assertEqual(error.message,
                f'{name} is in basics.myth. Write SUMMON "basics"; at the top to use it')

    def test_names_in_files_that_are_not_summoned(self):
        files = {'party':
            '?? QUEST fake()\nCHEST Hero |<| GOLD hp; |>|\nQUEST hit(GOLD a) |<| ECHO(a); |>|'}
        for body, message in {
            'hit(1);': """'hit' is in party.myth. Write SUMMON "party"; at the top to use it""",
            'Hero h;': """'Hero' is in party.myth. Write SUMMON "party"; at the top to use it""",
            'fake();': "There is no QUEST named 'fake'",
            'hits(1);': "There is no QUEST named 'hits'",
        }.items():
            errors = check_source(olympus(body), files=files).errors
            self.assertEqual([error.message for error in errors], [message])
        self.assertEqual(check_source(olympus('hit(1);', 'party'), files=files).errors, [])
