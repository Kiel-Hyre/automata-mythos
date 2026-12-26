"""
Mistakes that C lets through. Mythos has to stop at each of them, either while
compiling or with a message that has a line number.
"""
from backend.apps.lexxer.generate.myth.compiler import compile_source

from .runner import RunTestCase, olympus

BIGGEST = 9223372036854775807
SMALLEST = '-9223372036854775807 - 1'


class HeldQuestTests(RunTestCase):

    def test_a_quest_that_is_not_there_yet(self):
        self.assertFails('''QUEST early() REWARD GOLD |<|
            BESTOW go();
            |>|
            GOLD a = early();
            QUEST<GOLD> go = zero;
            QUEST zero() REWARD GOLD |<| BESTOW 0; |>|''' + olympus('ECHO(a);'),
            'there is no QUEST in it yet', 2)


class NumberTests(RunTestCase):

    def test_gold_that_does_not_fit(self):
        for before, sum in [
            (f'GOLD x = {BIGGEST};', 'x + 1'),
            (f'GOLD x = {SMALLEST};', 'x - 1'),
            (f'GOLD x = {SMALLEST};', 'x + -1'),
            (f'GOLD x = {SMALLEST};', '-x'),
            (f'GOLD x = {SMALLEST};', 'x / -1'),
            (f'GOLD x = {SMALLEST};', 'x * -1'),
            (f'GOLD x = {SMALLEST};', '-1 * x'),
            ('GOLD x = 4294967296;', 'x * 2147483648'),
            ('GOLD x = 3037000500;', 'x * x'),
            ('GOLD x = 10;', 'x ^ 19'),
            ('GOLD x = -2;', 'x ^ 65'),
        ]:
            with self.subTest(f'{before} {sum}'):
                self.assertFails(olympus(f'{before}\nECHO({sum});'), 'too big for GOLD', 3)
        self.assertFails(olympus(f'GOLD x = {BIGGEST};\nx += 1;'), 'too big for GOLD', 3)

    def test_gold_that_just_fits(self):
        for sum, answer in [
            (f'{BIGGEST - 1} + 1', BIGGEST), (f'{SMALLEST} + 0', -BIGGEST - 1),
            (f'({SMALLEST}) * 1', -BIGGEST - 1), (f'1 * ({SMALLEST})', -BIGGEST - 1),
            ('4294967296 * 2147483647', 4294967296 * 2147483647),
            ('4294967296 * -2147483648', -BIGGEST - 1), ('-2 ^ 63 + 0 * 1', None),
            ('(-2) ^ 63', -BIGGEST - 1), ('2 ^ 62', 2 ** 62), ('0 * 9223372036854775807', 0),
            ('(-1) ^ 1000001', -1), ('3037000499 ^ 2', 3037000499 ** 2),
            ('1 ^ 9223372036854775807', 1), ('0 ^ 9223372036854775807', 0),
        ]:
            with self.subTest(sum):
                if answer is None:
                    self.assertFails(olympus(f'ECHO({sum});'), 'too big for GOLD', 2)
                else:
                    self.assertPrints(olympus(f'ECHO({sum});'), str(answer))

    def test_silver_is_always_a_number(self):
        for sum, message in [
            ('10.0 ^ 400', 'too big for SILVER'), ('-(10.0 ^ 400)', 'too big for SILVER'),
            ('10.0 ^ 300 * 10.0 ^ 300', 'too big for SILVER'),
            ('10.0 ^ 300 / 10.0 ^ -300', 'too big for SILVER'),
            ('(-1.0) ^ 0.5', 'has no answer'), ('0.0 / 0', "Can't divide by zero"),
            ('SILVER("' + '9' * 400 + '")', 'too big for SILVER'),
        ]:
            with self.subTest(sum):
                self.assertFails(olympus(f'ECHO({sum});'), message, 2)


class LoopTests(RunTestCase):

    def test_counting_to_the_end_of_gold(self):
        self.assertPrints(olympus(f'''
            CHRONO (GOLD i PAST {BIGGEST - 1} FUTURE {BIGGEST}) |<| ECHO(i); |>|
            CHRONO (GOLD i PAST 1 - {BIGGEST} FUTURE {SMALLEST} DAY -5) |<| ECHO(i); |>|
            '''), str(BIGGEST - 1), str(BIGGEST), str(1 - BIGGEST))

    def test_steps_that_get_nowhere(self):
        self.assertFails(olympus(
            'GOLD d;\nCHRONO (GOLD i PAST 1 FUTURE 3 DAY d) |<| |>|'), 'DAY is too small', 3)
        self.assertFails(olympus(
            'SILVER s = 10.0 ^ 20;\nCHRONO (SILVER i PAST s FUTURE s * 2) |<| |>|'),
            'DAY is too small', 3)


class PandoraTests(RunTestCase):
    CHEST = 'CHEST Box |<| GOLD n; Box next = NONE; PANDORA GOLD id = 1; |>|\n'

    def assertErrors(self, source, *messages):
        errors = compile_source(self.CHEST + source).errors
        self.assertEqual(len(errors), len(messages), errors)
        for error, message in zip(errors, messages):
            self.assertIn(message, error.message)

    def test_not_changed_directly(self):
        self.assertErrors('PANDORA GOLD A[] = {1};\nBox made;\nPANDORA Box B = made;\n' + olympus(
            'A[0] = 2; B.n = 1; B.next = NONE; OFFER(B.n); made.id = 2;'),
            *["is a PANDORA and can't be changed"] * 5)

    def test_not_changed_under_another_name(self):
        change = 'QUEST change(Box b) |<|\nBox c = b; c.next.n = 1; |>|\n'
        pandora = 'Box made;\nPANDORA Box B = made;\n'
        self.assertErrors(pandora + olympus('Box c = B; c.n = 1;'),
            "'B' is a PANDORA and can't be changed, but 'c' is changed on line 5")
        self.assertErrors(change + pandora + olympus('change(B);'),
            "but 'b' is changed on line 3")
        self.assertErrors(change.replace('b)', 'x)').replace('= b', '= x')
            + 'QUEST through(Box b) |<| change(b); |>|\n' + pandora + olympus('through(B);'),
            "but 'b' is changed on line 4")
        self.assertErrors(pandora + olympus('Box list[2]; list[0] = B;'), "can't be stored")
        self.assertErrors('QUEST same(Box b) REWARD Box |<| BESTOW b; |>|\n' + pandora
            + olympus('Box c = same(B); c.n = 1;'), "but 'b' is changed on line 2")
        self.assertErrors('Box made;\nPANDORA Box ALL[] = {made};\n' + olympus(
            'HERMES (Box b IN ALL) |<| b.n = 1; |>|'), "but 'b' is changed on line 5")

    def test_reading_is_fine(self):
        self.assertPrints(self.CHEST + '''
            QUEST total(Box first) REWARD GOLD |<|
              GOLD sum;
              PROPHECY (first != NONE) |<| sum += first.n; first = first.next; |>|
              BESTOW sum;
            |>|
            QUEST size(GOLD list[]) REWARD GOLD |<| GOLD n; HERMES (GOLD x IN list) |<| n += 1; |>| BESTOW n; |>|
            PANDORA GOLD A[] = {1, 2};
            ''' + olympus('''
            Box made; made.n = 3; made.next = made.next;
            PANDORA Box B = made;
            PANDORA Box C = B;
            Box also = B;
            GOLD n = B.n; n += 1;
            ECHO(total(B) + also.n + C.n + n + size(A));
            '''), '15')

    def test_the_name_of_a_chrono(self):
        self.assertErrors(olympus('CHRONO (GOLD i PAST 1 FUTURE 3) |<| i = 1; OFFER(i); |>|'),
            *["counted by its CHRONO"] * 2)
        self.assertPrints(self.CHEST + olympus(
            'GOLD i; CHRONO (i PAST 1 FUTURE 9) |<| i += 3; |>| ECHO(i);'), '13')
