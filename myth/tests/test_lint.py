import unittest

from myth.compiler import check_source

from .runner import olympus


class LintTests(unittest.TestCase):

    def assertWarnings(self, source, *expected):
        """Each expected warning is (line, column, part of the message)."""
        result = check_source(source)
        self.assertEqual(result.errors, [])
        self.assertEqual(
            [(w.line, w.char_line) for w in result.warnings], [w[:2] for w in expected], result.warnings)
        for warning, (_, _, message) in zip(result.warnings, expected):
            self.assertIn(message, warning.message)

    def assertBodyWarnings(self, cases):
        for body, *expected in cases:
            with self.subTest(body):
                self.assertWarnings(olympus(body), *expected)

    def test_unused_names(self):
        self.assertBodyWarnings([
            ('GOLD x;', (2, 6, "'x' is never used")),
            ('GOLD x = 1; x = 2; x += 3;', (2, 6, "'x' is given values that are never used")),
            ('GOLD x = 1; GOLD y = x; ECHO(y);',),
            ('GOLD _x;',),
            ('GOLD x; OFFER(x);',),
            ('CHRONO (GOLD i PAST 1 FUTURE 3) |<| ECHO("again"); |>|',),
        ])
        self.assertWarnings('QUEST f(GOLD a, GOLD b) REWARD GOLD |<| BESTOW a; |>|\n' + olympus(''),
            (1, 7, "'f' is never called"), (1, 22, "'b' is never used"))
        self.assertWarnings('QUEST f() |<| f(); |>|\n' + olympus(''), (1, 7, "'f' is never called"))
        self.assertWarnings('CHEST A |<| A a = NONE; |>|\nCHEST B |<| GOLD x; |>|\n' + olympus('B b; ECHO(b.x);'),
            (1, 7, "'A' is never used"))

    def test_generics(self):
        self.assertWarnings('QUEST f<T>(T x, GOLD n) |<| T y = x; GOLD z; |>|' + olympus('f(1, 2); f("", 2);'),
            (1, 22, "'n' is never used"), (1, 31, "'y' is never used"), (1, 43, "'z' is never used"))
        self.assertWarnings('QUEST f<T>(T x) |<| f(x); f(5); |>|' + olympus(''), (1, 7, "'f' is never called"))
        self.assertWarnings('QUEST f<T>(T x, QUEST<T> how(T y)) |<| how(x); |>|QUEST g(GOLD a) REWARD GOLD |<| BESTOW a; |>|'
            + olympus('f(1, g);'))

    def test_held_quests(self):
        quests = 'QUEST x() |<| |>|\nQUEST y() |<| |>|\n'
        self.assertWarnings(quests + olympus('QUEST f = x; f();'), (2, 7, "'y' is never called"))
        self.assertWarnings(quests + olympus('QUEST f = x; y();'), (4, 7, "'f' is never used"))
        self.assertWarnings(quests + 'CHEST A |<| QUEST f = x; QUEST g = y; |>|' + olympus('A a; a.f();'))

    def test_hidden_names(self):
        self.assertWarnings('GOLD x = 1;\n' + olympus('ECHO(x); GOLD x = 2; ECHO(x);'),
            (3, 15, "'x' hides the one from line 1"))

    def test_code_that_never_runs(self):
        self.assertWarnings('QUEST f() REWARD GOLD |<| BESTOW 1; ECHO(2); ECHO(3); |>|\n' + olympus('f();'),
            (1, 37, 'This can never run'))
        self.assertBodyWarnings([
            ('PROPHECY (1 < 2) |<| STOP; ECHO(1); |>|', (2, 28, 'never gets past line 2')),
            ('PROPHECY (CURSED) |<| ECHO(1); |>|', (2, 11, 'This loop never runs')),
            ('PROPHECY (BLESSED) |<| ECHO(1); |>|', (2, 11, 'This loop never ends')),
            ('PROPHECY (BLESSED) |<| TRIAL (1 > 2) |<| STOP; |>| |>|',),
        ])

    def test_conditions_and_blocks(self):
        self.assertBodyWarnings([
            ('TRIAL (BLESSED) |<| ECHO(1); |>|', (2, 8, 'always BLESSED')),
            ('TRIAL (1 > 2) |<| |>|', (2, 10, 'Nothing happens')),
            ('HERMES (SONG c IN "abc") |<| |>|', (2, 1, 'This loop is empty')),
        ])

    def test_hydra(self):
        self.assertBodyWarnings([
            ('HYDRA (1) |<| HEAD (1): ECHO(1); CHOP; |>|', (2, 1, 'when no HEAD fits')),
            ('HYDRA (1 < 2) |<| HEAD (CURSED): CHOP; HEAD (BLESSED): ECHO(1); CHOP; |>|',),
            ('HYDRA (1) |<|\nHEAD (1): ECHO(1); CHOP;\nHEAD (1): ECHO(2); CHOP; SLAIN: |>|',
                (4, 1, 'line 3 has the same value')),
            ('HYDRA (1) |<|\nHEAD (1):\nHEAD (2): ECHO(2); CHOP;\nSLAIN: ECHO(3); |>|',),
            ('HYDRA (1) |<|\nHEAD (1): TRIAL (1 > 2) |<| CHOP; |>| VERDICT |<| ECHO(1); CHOP; |>|\nSLAIN: ECHO(3); |>|',),
        ])
        self.assertWarnings('QUEST f() |<| HYDRA (1) |<| HEAD (1): BESTOW; CHOP; SLAIN: BESTOW; |>| |>|\n'
            + olympus('f();'))

    def test_items_that_are_not_there(self):
        self.assertBodyWarnings([
            ('GOLD a[3]; ECHO(a[2]);',),
            ('GOLD a[3]; ECHO(a[3]);', (2, 19, "'a' has 3 items, counted from 0, so there is no item 3")),
            ('GOLD a[] = {1, 2}; a[2] = 1;', (2, 22, 'there is no item 2')),
            ('GOLD a[2][5]; ECHO(a[1][4]);',),
            ('SONG s = "abc"; ECHO(s[-1]);', (2, 24, 'no items below 0')),
            ('GOLD a[1]; GOLD b[5]; a = b; ECHO(a[4]);',),
        ])

    def test_values(self):
        self.assertBodyWarnings([
            ('1 + 2;', (2, 3, 'not used for anything')),
            ('GOLD a[1]; GEMINI(a);', (2, 12, 'not used for anything')),
            ('GOLD x; x == 1;', (2, 11, "Did you mean '='?")),
            ('GOLD x; x = x; ECHO(x);', (2, 11, 'the value it already has')),
            ('ECHO(1 / 0);', (2, 8, 'always divides by zero')),
            ('SILVER x = 1 / 2; ECHO(x);', (2, 14, 'drops the decimals')),
            ('SILVER x = 1 / 2.0; ECHO(x); ECHO(1 / 2);',),
        ])
