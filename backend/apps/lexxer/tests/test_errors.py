"""
What the compiler says about programs it can't compile.
"""
import unittest

from backend.apps.lexxer.generate.myth.compiler import _syntax, compile_source

from .runner import olympus


class ErrorTestCase(unittest.TestCase):
    code = None

    def assertErrors(self, source, *expected):
        """Each expected error is (line, column, part of the message)."""
        errors = compile_source(source).errors
        self.assertEqual(
            [(e.line, e.char_line) for e in errors], [e[:2] for e in expected], errors)
        for error, (_, _, message) in zip(errors, expected):
            self.assertIn(message, error.message)
            self.assertEqual(error.code, self.code)

    def assertBodyErrors(self, cases):
        for body, *expected in cases:
            with self.subTest(body):
                self.assertErrors(olympus(body), *expected)


class LexicalErrorTests(ErrorTestCase):
    code = 'lexical'

    def test_errors(self):
        self.assertBodyErrors([
            ('GOLD x = 5 @ 2;\nx = 1 $ 1;',
                (2, 12, "Character not found '@'"), (3, 7, "Character not found '$'")),
            ('SONG s = "abc;', (2, 10, 'closing quotation mark')),
            ('GOLD 2x = 1;', (2, 6, "names can't start with a digit")),
            (r'ECHO("a\qb");', (2, 8, r"Unknown escape '\q'")),
        ])

    def test_windows_line_endings(self):
        self.assertErrors('OLYMPUS |<|\r\nECHO(1);\r\n|>|\r\n')
        self.assertErrors('OLYMPUS |<|\r\nECHO(#);\r\n|>|\r\n', (2, 6, "'#'"))

    def test_comments(self):
        self.assertErrors('?? @ # $\n' + olympus('ECHO("?? not a comment"); ?? but this is'))


class SyntaxErrorTests(ErrorTestCase):
    code = 'syntax'

    def test_the_grammar_has_no_conflicts(self):
        self.assertEqual(_syntax.grammar_problems, '')

    def test_missing_punctuation_does_not_hide_later_errors(self):
        self.assertBodyErrors([
            ('GOLD x = 5\nECHO(x)\nx = 1;',
                (2, 11, "Missing ';' after '5'"), (3, 8, "Missing ';' after ')'")),
            ('ECHO(1\nECHO(2;',
                (2, 7, "Missing ')' after '1'"), (2, 7, "Missing ';' after '1'"),
                (3, 7, "Missing ')' after '2'")),
            ('GOLD a[2;', (2, 9, "Missing ']' after '2'")),
            ('GOLD a[2] = {1, 2;', (2, 18, "Missing '}' after '2'")),
            ('HYDRA (1) |<| HEAD (1) ECHO(1); |>|', (2, 23, "Missing ':' after ')'")),
            ('STOP', (2, 5, "Missing ';' after 'STOP'")),
        ])

    def test_unexpected_tokens(self):
        self.assertBodyErrors([
            ('GOLD = 5;', (2, 6, "Expected a name but found '='")),
            ('GOLD ECHO = 5;', (2, 6, "'ECHO', which is a reserved word")),
            ('GEMINI();', (2, 8, 'Expected a value')),
            ('GOLD GEMINI = 5;', (2, 6, "'GEMINI', which is a reserved word")),
            ('GOLD a[2]; GOLD b[2] = a;', (2, 24, 'leave the size out: GOLD a[] = other;')),
            ('GOLD x = ;', (2, 10, "Expected a value but found ';'")),
            ('ECHO(1 + );', (2, 10, "Expected a value but found ')'")),
            ('GOLD x; x++;', (2, 11, 'Mythos has no ++. Write x += 1; instead')),
            ('GOLD x; ECHO(x--);', (2, 17, 'Mythos has no --. Write x -= 1; instead')),
            ('ECHO(MEASURE(1,));', (2, 16, "Expected a value but found ')'")),
            ('TRIAL (1 == 1) ECHO(1);', (2, 16, "Expected '|<|' to open a block")),
            ('TRIAL 1 == 1 |<| |>|', (2, 7, "Expected '(' but found '1'")),
            ('VERDICT |<| |>|', (2, 1, 'VERDICT must come right after a TRIAL')),
            ('HEAD (1): ECHO(1);', (2, 1, 'HEAD can only be used inside a HYDRA')),
            ('HYDRA (1) |<| ECHO(1); |>|', (2, 15, "Unexpected 'ECHO'")),
            ('QUEST f() |<| |>|', (2, 1, 'A QUEST must be written before OLYMPUS')),
            (']', (2, 1, "Unexpected ']'")),
        ])

    def test_program_shape(self):
        self.assertErrors('', (1, 1, 'needs an OLYMPUS'))
        self.assertErrors('GOLD x;', (1, 8, 'needs an OLYMPUS'))
        self.assertErrors('|<|\nECHO(1);\n|>|', (1, 1, 'OLYMPUS keyword is missing'))
        self.assertErrors('ECHO(1);\n' + olympus(''), (1, 1, 'before the OLYMPUS block'))
        self.assertErrors('OLYMPUS |<|\nECHO(1);', (2, 9, "missing its '|>|'"))
        self.assertErrors('OLYMPUS |<|\nECHO(1)', (2, 8, "Missing ';' at the end"))
        self.assertErrors(olympus('') + 'GOLD x;', (4, 1, 'Nothing can come after'))
        self.assertErrors('QUEST f(GOLD a,) |<| |>|' + olympus(''), (1, 16, 'Unexpected'))

    def test_arrays_in_the_wrong_place(self):
        for quest, *error in [
            ('QUEST f() REWARD GOLD[3] |<| |>|', 23, 'leave it out and write []'),
            ('QUEST f(GOLD a[3]) |<| |>|', 16, 'leave it out and write []'),
            ('QUEST f() REWARD GOLD[] |<| BESTOW {1}; |>|', 36, 'like GOLD list[] = {1, 2};'),
        ]:
            with self.subTest(quest):
                self.assertErrors(quest + '\n' + olympus(''), (1, *error))
        for body, column in [('f({1});', 3), ('a = {1};', 5), ('GOLD a[1] {1};', 11), ('GOLD a = {1};', 10)]:
            with self.subTest(body):
                self.assertErrors(olympus(body), (2, column, 'like GOLD list[] = {1, 2};'))
        self.assertErrors(olympus('TRIAL (BLESSED) { }'), (2, 17, "Expected '|<|' to open a block"))


class SemanticErrorTests(ErrorTestCase):
    code = 'semantic'

    def test_names(self):
        self.assertBodyErrors([
            ('GOLD score; ECHO(scor);', (2, 18, "'scor' is not declared. Did you mean 'score'?")),
            ('ECHO(x); GOLD x;', (2, 6, "'x' is not declared")),
            ('GOLD x = x;', (2, 10, "'x' is not declared")),
            ('TRIAL (BLESSED) |<| GOLD x; |>| x = 1;', (2, 33, "'x' is not declared")),
            ('CHRONO (GOLD i PAST i FUTURE 2) |<| |>|', (2, 21, "'i' is not declared")),
            ('GOLD x;\nSONG x;', (3, 6, "'x' is already declared in this block")),
            ('Mesure("a");', (2, 1, "no QUEST named 'Mesure'. Did you mean 'MEASURE'?")),
            ('Hero h;', (2, 1, "There is no CHEST named 'Hero'")),
            ('GOLD x; x(1);', (2, 9, "'x' is not a QUEST")),
            ('ECHO(MEASURE);', (2, 6, "'MEASURE' is a QUEST. Call it")),
        ])
        self.assertErrors('GOLD a;\nQUEST a() |<| |>|\n' + olympus(''),
            (2, 7, "'a' is already declared on line 1"))
        self.assertErrors('GOLD a = b;\nGOLD b = 1;\n' + olympus(''), (1, 10, "'b' is not declared"))
        self.assertErrors('QUEST f(GOLD a, SONG a) |<| |>|\n' + olympus(''), (1, 22, 'already declared'))

    def test_one_mistake_is_reported_once(self):
        self.assertBodyErrors([
            ('GOLD x = nope + 1 * 2; ECHO(x);', (2, 10, 'not declared')),
            ('Nope n; n.x = 1; ECHO(n.x + 1);', (2, 1, 'no CHEST named')),
        ])

    def test_types(self):
        self.assertBodyErrors([
            ('GOLD x = "text";', (2, 10, 'x needs GOLD but got SONG. Use GOLD(...)')),
            ('GOLD x = 1.5;', (2, 10, 'to drop the decimals')),
            ('SONG s = 5;', (2, 10, 'Use SONG(...)')),
            ('FATE f = 1;', (2, 10, 'f needs FATE but got GOLD')),
            ('GOLD x; x += 1.5;', (2, 14, 'x needs GOLD but got SILVER')),
            ('GOLD x; x += "a";', (2, 14, 'x needs GOLD but got SONG')),
            ('GOLD x = NONE;', (2, 10, 'Only a CHEST can be NONE, but x is GOLD')),
            ('ECHO(1 - "a");', (2, 8, "- doesn't work between GOLD and SONG")),
            ('ECHO(1 < 2 < 3);', (2, 12, "< doesn't work between FATE and GOLD")),
            ('ECHO(1 == "1");', (2, 8, "== doesn't work between GOLD and SONG")),
            ('ECHO(1 AND 2);', (2, 8, "AND doesn't work between GOLD and GOLD")),
            ('ECHO(-"a");', (2, 6, '- needs GOLD or SILVER but got SONG')),
            ('ECHO(NOT 1);', (2, 6, 'NOT needs a FATE but got GOLD')),
            ('ECHO(NONE);', (2, 6, "ECHO can't show NONE")),
            ('TRIAL (1) |<| |>|', (2, 8, 'TRIAL needs a FATE (BLESSED or CURSED) but got GOLD')),
            ('PROPHECY ("a") |<| |>|', (2, 11, 'PROPHECY needs a FATE')),
            ('HYDRA (1) |<| HEAD ("a"): CHOP; |>|', (2, 21, 'This HEAD needs GOLD but got SONG')),
            ('CHRONO (SONG s PAST 1 FUTURE 2) |<| |>|', (2, 14, 'counts with GOLD or SILVER')),
            ('CHRONO (GOLD i PAST 1 FUTURE 2 DAY 0) |<| |>|', (2, 36, 'DAY 0 would never move')),
            ('HERMES (GOLD i IN 5) |<| |>|', (2, 19, 'HERMES needs an array or a SONG')),
            ('HERMES (GOLD i IN "abc") |<| |>|', (2, 14, 'HERMES gives SONG values')),
            ('GOLD x; ECHO(x.y);', (2, 16, 'GOLD has no fields')),
            ('GOLD x; ECHO(x[0]);', (2, 15, '[ ] needs an array or a SONG')),
            ('ECHO(9223372036854775808);', (2, 6, 'too big for GOLD')),
            ('ECHO(GOLD(BLESSED));', (2, 11, 'GOLD(...) converts SONG, GOLD or SILVER, not FATE')),
            ('GOLD a[1]; ECHO(SONG(a));', (2, 22, 'not an array (GOLD[])')),
        ])

    def test_arrays(self):
        self.assertBodyErrors([
            ('GOLD a[2] = {1, 2, 3};', (2, 13, '3 values do not fit in an array of 2')),
            ('GOLD a[2] = {1, "b"};', (2, 17, 'This array needs GOLD but got SONG')),
            ('GOLD a[2] = {{1}};', (2, 14, 'nested deeper than its declaration')),
            ('GOLD a[2][2] = {1};', (2, 17, 'This array needs GOLD[] but got GOLD')),
            ('GOLD a["x"];', (2, 8, 'An array size needs GOLD')),
            ('GOLD a[2]; ECHO(a[1.0]);', (2, 19, 'An index needs GOLD')),
            ('GOLD a[2]; ECHO(a);', (2, 17, "ECHO can't show an array (GOLD[])")),
            ('GOLD a[2]; GOLD b[2]; ECHO(a == b);', (2, 30, "== doesn't work between")),
            ('SONG s = "abc"; s[0] = "x";', (2, 18, "characters of a SONG can't be changed")),
        ])

    def test_chests(self):
        hero = 'CHEST Hero |<| GOLD hp; PANDORA SONG kind = "x"; |>|\n'
        self.assertErrors(hero + olympus('Hero h; ECHO(h.hpp);\nh.kind = "y";\nECHO(h); OFFER(h);'),
            (3, 16, "Hero has no field named 'hpp'. Did you mean 'hp'?"),
            (4, 3, "'kind' is a PANDORA"),
            (5, 6, "ECHO can't show a Hero"), (5, 16, "OFFER can't read a whole Hero"))
        self.assertErrors('CHEST A |<| GOLD x; SONG x; |>|\n' + olympus(''), (1, 26, 'already has a field'))
        self.assertErrors('CHEST A |<| B b; |>|\nCHEST B |<| A a[2]; |>|\n' + olympus(''),
            (1, 15, 'A would contain itself forever'), (2, 15, 'B would contain itself forever'))

    def test_pandora(self):
        self.assertErrors('PANDORA GOLD PI = 3;\nPANDORA GOLD A[2] = {1, 2};\nPANDORA GOLD NOPE;\n'
            + olympus('PI = 4;\nPI += 1;\nA[0] = 1;\nOFFER(PI);\nCHRONO (PI PAST 1 FUTURE 2) |<| |>|'),
            (3, 14, 'NOPE needs a value'), (5, 1, "can't be changed"), (6, 1, "can't be changed"),
            (7, 2, "can't be changed"), (8, 7, "can't be changed"), (9, 9, "can't be changed"))

    def test_quests(self):
        quests = ('QUEST add(GOLD a, GOLD b) REWARD GOLD |<| BESTOW a + b; |>|\n'
            'QUEST hello() |<| ECHO("hi"); |>|\n')
        self.assertErrors(quests + olympus('add(1);\nadd(1, "b");\nGOLD x = hello();\nadd(1, 2) = 3;'),
            (4, 1, 'add takes 2 values but got 1'), (5, 8, "'b' of add needs GOLD but got SONG"),
            (6, 10, 'hello has no REWARD, so it has no value to use'),
            (7, 1, "Can't assign to the result of a QUEST"))
        self.assertErrors('QUEST f() REWARD GOLD |<| BESTOW; |>|\n' + olympus(''), (1, 27, 'must BESTOW a value'))
        self.assertErrors('QUEST f() REWARD GOLD |<| BESTOW "a"; |>|\n' + olympus(''), (1, 34, 'The REWARD of f needs GOLD'))
        self.assertErrors('QUEST f() |<| BESTOW 1; |>|\n' + olympus(''), (1, 15, 'f has no REWARD'))
        for quest, *error in [
            ('QUEST f() REWARD GOLD |<| GOLD a[3]; BESTOW a; |>|', 45, 'gives back a GOLD[] array, so write REWARD GOLD[]'),
            ('QUEST f() REWARD GOLD[] |<| GOLD a[1][1]; BESTOW a; |>|', 50, 'so write REWARD GOLD[][]'),
            ('QUEST f() REWARD GOLD[] |<| SONG a[1]; BESTOW a; |>|', 47, 'needs GOLD[] but got SONG[]'),
            ('QUEST f() REWARD GOLD[] |<| BESTOW 1; |>|', 36, 'needs GOLD[] but got GOLD'),
            ('QUEST f() REWARD GOLD[] |<| BESTOW NONE; |>|', 36, 'Only a CHEST can be NONE, but the REWARD of f is GOLD[]'),
            ('QUEST f() REWARD GOLD[] |<| |>|', 7, 'f promises a REWARD of GOLD[]'),
            ('PANDORA GOLD A[] = {1}; QUEST f() REWARD GOLD[] |<| BESTOW A; |>|', 60, "'A' is a PANDORA"),
        ]:
            with self.subTest(quest):
                self.assertErrors(quest + '\n' + olympus(''), (1, *error))
        self.assertErrors('QUEST f() REWARD GOLD[] |<| GOLD a[1]; BESTOW a; |>|\n'
            + olympus('GOLD x = f();\nSONG s[] = f();\nECHO(f());'), (3, 6, 'so write GOLD x[]'),
            (4, 12, 's needs SONG[] but got GOLD[]'), (5, 6, "can't show an array"))

    def test_a_reward_must_always_be_given(self):
        for body in ('', 'TRIAL (BLESSED) |<| BESTOW 1; |>|',
                'HYDRA (1) |<| HEAD (1): CHOP; SLAIN: BESTOW 1; |>|',
                'HYDRA (1) |<| HEAD (1): BESTOW 1; |>|',
                'PROPHECY (BLESSED) |<| TRIAL (BLESSED) |<| STOP; |>| BESTOW 1; |>|',
                'CHRONO (GOLD i PAST 1 FUTURE 2) |<| BESTOW 1; |>|'):
            with self.subTest(body):
                self.assertErrors(f'QUEST f() REWARD GOLD |<| {body} |>|\n' + olympus(''),
                    (1, 7, 'can reach its end without a BESTOW'))

    def test_gemini(self):
        self.assertBodyErrors([
            ('GOLD x = GEMINI(5);', (2, 17, 'GEMINI copies a CHEST or an array, not GOLD. GOLD is always copied, so leave GEMINI out')),
            ('ECHO(GEMINI(NONE) == NONE);', (2, 13, 'GEMINI copies a CHEST or an array, not NONE')),
            ('GOLD a[2]; GEMINI(a) = a;', (2, 12, "Can't assign to")),
        ])

    def test_an_array_from_another_one(self):
        self.assertBodyErrors([
            ('GOLD a[2]; GOLD b = a;', (2, 17, 'This gets a GOLD[] array, so write GOLD b[]')),
            ('GOLD a[2][2]; GOLD b[] = GEMINI(a);', (2, 20, 'so write GOLD b[][]')),
            ('GOLD a[2]; GOLD b[][] = a;', (2, 17, 'so write GOLD b[]')),
            ('GOLD a[2]; SONG b[] = a;', (2, 23, 'b needs SONG[] but got GOLD[]')),
            ('GOLD b[] = 5;', (2, 12, 'b needs GOLD[] but got GOLD')),
            ('GOLD b[] = b;', (2, 12, "'b' is not declared")),
            ('PANDORA GOLD a[] = {1}; GOLD b[] = a; b[0] = 2;', (2, 36, "'a' is a PANDORA and can't be changed")),
        ])
        self.assertBodyErrors([('PANDORA GOLD a[] = {1}; GOLD b[] = GEMINI(a); b[0] = 2;',)])

    def test_a_head_must_end(self):
        needs = 'This HEAD needs CHOP; at its end'
        self.assertBodyErrors([
            ('HYDRA (1) |<|\nHEAD (1): ECHO(1);\nHEAD (2): ECHO(2);\nSLAIN: ECHO(3); |>|', (3, 1, needs), (4, 1, needs)),
            ('HYDRA (1) |<|\nHEAD (1): ECHO(1); |>|', (3, 1, needs)),
            ('HYDRA (1) |<|\nHEAD (1): |>|', (3, 1, needs)),
            ('HYDRA (1) |<|\nHEAD (1): TRIAL (1 > 2) |<| CHOP; |>|\nSLAIN: |>|', (3, 1, needs)),
            ('HYDRA (1) |<|\nHEAD (1): HYDRA (2) |<| HEAD (2): CHOP; |>|\nSLAIN: |>|', (3, 1, needs)),
            ('HYDRA (1) |<|\nHEAD (1): PROPHECY (BLESSED) |<| STOP; |>|\nSLAIN: |>|', (3, 1, needs)),
        ])
        for body in ('HEAD (1): ECHO(1); CHOP;', 'HEAD (1): SLAIN: ECHO(1);', 'HEAD (1): HEAD (2): STOP;',
                'HEAD (1): SKIP; SLAIN: ECHO(1);', 'HEAD (1): PROPHECY (BLESSED) |<| ECHO(1); |>|',
                'HEAD (1): TRIAL (1 > 2) |<| STOP; |>| VERDICT |<| CHOP; |>|'):
            with self.subTest(body):
                self.assertErrors(olympus(f'PROPHECY (1 > 2) |<| HYDRA (1) |<| {body} |>| |>|'))
        self.assertErrors('QUEST f() |<| HYDRA (1) |<| HEAD (1): BESTOW; |>| |>|\n' + olympus('f();'))

    def test_words_in_the_wrong_place(self):
        self.assertBodyErrors([
            ('STOP;', (2, 1, 'STOP can only be used inside a CHRONO')),
            ('HYDRA (1) |<| HEAD (1): SKIP; |>|', (2, 25, 'SKIP can only be used inside')),
            ('PROPHECY (BLESSED) |<| CHOP; |>|', (2, 24, 'CHOP can only be used inside a HYDRA')),
            ('BESTOW 1;', (2, 1, 'BESTOW can only be used inside a QUEST')),
        ])

    def test_a_program_that_is_too_deep(self):
        errors = compile_source(olympus('ECHO(' + '1+' * 5000 + '1);')).errors
        self.assertIn('nested too deeply', errors[0].message)
