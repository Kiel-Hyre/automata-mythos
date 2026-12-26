"""
What programs do once they are compiled.
"""
from .runner import RunTestCase, olympus


class ExpressionTests(RunTestCase):

    def check(self, *pairs):
        source = olympus('\n'.join(f'ECHO({code});' for code, _ in pairs))
        self.assertPrints(source, *(shown for _, shown in pairs))

    def test_order_of_operations(self):
        self.check(
            ('1 + 2 * 3', '7'),
            ('(1 + 2) * 3', '9'),
            ('10 - 3 - 2', '5'),
            ('100 / 10 / 5', '2'),
            ('2 ^ 3 ^ 2', '512'),
            ('-2 ^ 2', '-4'),
            ('2 ^ 3 * 2', '16'),
            ('1 + 2 == 3 AND 2 < 1 OR BLESSED', 'BLESSED'),
            ('NOT 1 == 2', 'BLESSED'),
            ('NOT BLESSED OR BLESSED', 'BLESSED'))

    def test_gold(self):
        self.check(
            ('7 / 2', '3'),
            ('-7 / 2', '-3'),
            ('7 % 3', '1'),
            ('-7 % 3', '-1'),
            ('0', '0'),
            ('9223372036854775807', '9223372036854775807'),
            ('-9223372036854775807 - 1', '-9223372036854775808'),
            ('(-9223372036854775807 - 1) / -1', '-9223372036854775808'),
            ('2 ^ 62', '4611686018427387904'),
            ('3 ^ 0', '1'),
            ('--5', '5'))

    def test_silver(self):
        self.check(
            ('1.0', '1.0'),
            ('1.5 + 1', '2.5'),
            ('1 / 2.0', '0.5'),
            ('1.0 / 3', '0.33333'),
            ('2.0 / 3', '0.66667'),
            ('0.1 + 0.2', '0.3'),
            ('0.999999', '1.0'),
            ('99.999999', '100.0'),
            ('1.05', '1.05'),
            ('10.00001', '10.00001'),
            ('-0.5', '-0.5'),
            ('-0.000001', '0.0'),
            ('7.5 % 2', '1.5'),
            ('-7.5 % 2', '-1.5'),
            ('2.0 ^ 0.5', '1.41421'),
            ('2 ^ 0.5', '1.41421'),
            ('2.0 ^ -1', '0.5'),
            ('123456789012345.5', '123456789012345.5'),
            ('10.0 ^ 15', '1.0e+15'),
            ('1.5 * 10.0 ^ 20', '1.5e+20'),
            ('10.0 ^ 400', 'inf'),
            ('-(10.0 ^ 400)', '-inf'),
            ('(-1.0) ^ 0.5', 'nan'))

    def test_songs(self):
        self.check(
            ('"a" + "b" + "c"', 'abc'),
            ('"n = " + 1 + 2', 'n = 12'),
            ('"n = " + (1 + 2)', 'n = 3'),
            ('1 + "!"', '1!'),
            ('"x" + 1.5 + BLESSED + CURSED', 'x1.5BLESSEDCURSED'),
            ('""', ''),
            (r'"tab\tquote\"slash\\"', 'tab\tquote"slash\\'),
            ('"héllo ñ 🔥"', 'héllo ñ 🔥'),
            ('length("héllo ñ 🔥")', '9'),
            ('length("")', '0'))
        self.assertPrints(olympus('SONG s = "héllo ñ 🔥"; ECHO(s[8] + s[1] + s[0]);'), '🔥éh')

    def test_comparing(self):
        self.check(
            ('"apple" < "banana"', 'BLESSED'),
            ('"app" < "apple"', 'BLESSED'),
            ('"b" > "apple"', 'BLESSED'),
            ('"same" == "sa" + "me"', 'BLESSED'),
            ('"same" != "same"', 'CURSED'),
            ('"" == ""', 'BLESSED'),
            ('1 == 1.0', 'BLESSED'),
            ('-1 < 1', 'BLESSED'),
            ('2.5 >= 2.5', 'BLESSED'),
            ('BLESSED == CURSED', 'CURSED'),
            ('BLESSED != CURSED', 'BLESSED'))

    def test_converting(self):
        self.check(
            ('toGold("42") + 1', '43'),
            ('toGold("  -42 ")', '-42'),
            ('toGold("9223372036854775807")', '9223372036854775807'),
            ('toGold(3.99)', '3'),
            ('toGold(-3.99)', '-3'),
            ('toSilver("2.50") * 2', '5.0'),
            ('toSilver("-0.125")', '-0.125'),
            ('toSilver("7")', '7.0'),
            ('toSilver(7)', '7.0'),
            ('toSong(12) + 3', '123'),
            ('toSong(BLESSED)', 'BLESSED'))

    def test_and_or_stop_early(self):
        self.assertPrints('''
            QUEST loud(FATE answer) REWARD FATE |<| ECHO("asked"); BESTOW answer; |>|
            ''' + olympus('''
            ECHO(CURSED AND loud(BLESSED));
            ECHO(BLESSED OR loud(BLESSED));
            ECHO(BLESSED AND loud(CURSED));
            '''), 'CURSED', 'BLESSED', 'asked', 'CURSED')


class VariableTests(RunTestCase):

    def test_values_before_anything_is_assigned(self):
        self.assertPrints(olympus('''
            GOLD g; SILVER s; SONG t; FATE f; GOLD a[2];
            ECHO(g); ECHO(s); ECHO("[" + t + "]"); ECHO(f); ECHO(a[1]);
            '''), '0', '0.0', '[]', 'CURSED', '0')

    def test_every_assignment(self):
        self.assertPrints(olympus('''
            GOLD x = 10;
            x += 5; ECHO(x);  x -= 3; ECHO(x);  x *= 2; ECHO(x);
            x /= 5; ECHO(x);  x ^= 3; ECHO(x);  x %= 10; ECHO(x);
            SILVER s = 1; s += 1; s /= 4; ECHO(s);
            SONG t = "a"; t += "b"; t += 1; ECHO(t);
            '''), '15', '12', '24', '4', '64', '4', '0.5', 'ab1')

    def test_several_names_in_one_declaration(self):
        self.assertPrints(olympus('GOLD a = 1, b, c[2] = {3, 4}; ECHO(a + b + c[1]);'), '5')

    def test_blocks_have_their_own_names(self):
        self.assertPrints('GOLD x = 1;\n' + olympus('''
            ECHO(x);
            GOLD x = 2;
            TRIAL (BLESSED) |<| GOLD x = 3; ECHO(x); |>|
            ECHO(x);
            '''), '1', '3', '2')

    def test_a_declaration_in_a_loop_starts_fresh(self):
        self.assertPrints(olympus('''
            CHRONO (GOLD i PAST 1 FUTURE 2) |<| GOLD n; n += i; ECHO(n); |>|
            '''), '1', '2')

    def test_globals_can_use_earlier_globals(self):
        self.assertPrints('''
            PANDORA GOLD SIDE = 3;
            GOLD area = SIDE * SIDE;
            QUEST grow() |<| area += 1; |>|
            ''' + olympus('grow(); grow(); ECHO(area);'), '11')


class FlowTests(RunTestCase):

    def test_trial(self):
        source = '''
            QUEST grade(GOLD n) REWARD SONG |<|
              TRIAL (n > 90) |<| BESTOW "A"; |>|
              RETRIAL (n > 80) |<| BESTOW "B"; |>|
              RETRIAL (n > 70) |<| BESTOW "C"; |>|
              VERDICT |<| BESTOW "F"; |>|
            |>|
            '''
        self.assertPrints(source + olympus(
            'ECHO(grade(95) + grade(85) + grade(75) + grade(10));'), 'ABCF')

    def test_chrono_includes_both_ends(self):
        self.assertPrints(olympus('''
            SONG s;
            CHRONO (GOLD i PAST 1 FUTURE 5) |<| s += i; |>|
            CHRONO (GOLD i PAST 0 FUTURE 10 DAY 5) |<| s += i; |>|
            CHRONO (GOLD i PAST 3 FUTURE 1 DAY -1) |<| s += i; |>|
            CHRONO (GOLD i PAST 3 FUTURE 1) |<| s += "never"; |>|
            ECHO(s);
            '''), '123450510321')

    def test_chrono_with_an_existing_name_and_a_silver_step(self):
        self.assertPrints(olympus('''
            GOLD i; GOLD a[1];
            CHRONO (i PAST 1 FUTURE 3) |<| |>|
            CHRONO (a[0] PAST 1 FUTURE 3) |<| ECHO(a[0]); |>|
            CHRONO (SILVER s PAST 0 FUTURE 1 DAY 0.5) |<| ECHO(s); |>|
            ECHO(i);
            '''), '1', '2', '3', '0.0', '0.5', '1.0', '4')

    def test_chrono_works_out_its_bounds_once(self):
        self.assertPrints(olympus('''
            GOLD end = 2;
            CHRONO (GOLD i PAST 1 FUTURE end) |<| end += 1; |>|
            ECHO(end);
            '''), '4')

    def test_skip_and_stop(self):
        self.assertPrints(olympus('''
            CHRONO (GOLD i PAST 1 FUTURE 10) |<|
              TRIAL (i % 2 == 0) |<| SKIP; |>|
              TRIAL (i > 6) |<| STOP; |>|
              ECHO(i);
            |>|
            GOLD n;
            PROPHECY (BLESSED) |<|
              n += 1;
              TRIAL (n < 3) |<| SKIP; |>|
              STOP;
            |>|
            ECHO(n);
            HERMES (SONG c IN "abcd") |<| TRIAL (c == "b") |<| SKIP; |>| TRIAL (c == "d") |<| STOP; |>| ECHO(c); |>|
            '''), '1', '3', '5', '3', 'a', 'c')

    def test_stop_only_leaves_the_nearest_loop(self):
        self.assertPrints(olympus('''
            CHRONO (GOLD i PAST 1 FUTURE 2) |<|
              PROPHECY (BLESSED) |<| STOP; |>|
              ECHO(i);
            |>|
            '''), '1', '2')

    def test_hermes(self):
        self.assertPrints(olympus('''
            GOLD a[] = {3, 1, 2};
            GOLD sum; SILVER s;
            HERMES (GOLD n IN a) |<| sum += n; n = 99; |>|
            HERMES (s IN a) |<| |>|
            ECHO(sum + a[0]); ECHO(s);
            HERMES (SONG c IN "ñ🔥!") |<| ECHO(c); |>|
            GOLD none[0];
            HERMES (GOLD n IN none) |<| ECHO("never"); |>|
            '''), '9', '2.0', 'ñ', '🔥', '!')

    def test_hydra(self):
        source = '''
            QUEST pick(GOLD n) |<|
              HYDRA (n) |<|
                HEAD (1): ECHO("one"); CHOP;
                HEAD (2): ECHO("two");
                HEAD (3): ECHO("three"); CHOP;
                SLAIN: ECHO("other");
              |>|
            |>|
            '''
        self.assertPrints(source + olympus('pick(1); pick(2); pick(3); pick(4);'),
            'one', 'two', 'three', 'three', 'other')

    def test_hydra_with_songs_and_loops(self):
        self.assertPrints(olympus('''
            HERMES (SONG c IN "abxc") |<|
              HYDRA (c) |<|
                HEAD ("a"): ECHO("first"); TRIAL (BLESSED) |<| CHOP; |>| ECHO("never"); CHOP;
                HEAD ("b"): SKIP;
                HEAD ("x"): STOP;
              |>|
              ECHO("after " + c);
            |>|
            '''), 'first', 'after a')


class QuestTests(RunTestCase):

    def test_recursion_and_order(self):
        self.assertPrints('''
            QUEST isEven(GOLD n) REWARD FATE |<|
              TRIAL (n == 0) |<| BESTOW BLESSED; |>| BESTOW isOdd(n - 1);
            |>|
            QUEST isOdd(GOLD n) REWARD FATE |<|
              TRIAL (n == 0) |<| BESTOW CURSED; |>| BESTOW isEven(n - 1);
            |>|
            QUEST fib(GOLD n) REWARD GOLD |<|
              TRIAL (n < 2) |<| BESTOW n; |>|
              BESTOW fib(n - 1) + fib(n - 2);
            |>|
            ''' + olympus('ECHO(isEven(10)); ECHO(fib(20));'), 'BLESSED', '6765')

    def test_values_are_copied_but_arrays_and_chests_are_shared(self):
        self.assertPrints('''
            CHEST Hero |<| GOLD hp = 10; |>|
            QUEST change(GOLD n, GOLD a[], Hero h) |<| n = 1; a[0] = 1; h.hp = 1; |>|
            ''' + olympus('''
            GOLD n = 5; GOLD a[1] = {5}; Hero h;
            change(n, a, h);
            ECHO(n); ECHO(a[0]); ECHO(h.hp);
            '''), '5', '1', '1')

    def test_leaving_early(self):
        self.assertPrints('''
            QUEST countdown(GOLD n) |<|
              PROPHECY (BLESSED) |<|
                TRIAL (n == 0) |<| BESTOW; |>|
                TRIAL (n < 0) |<| BESTOW NONE; |>|
                ECHO(n);
                n -= 1;
              |>|
            |>|
            ''' + olympus('countdown(2); countdown(-1);'), '2', '1')

    def test_a_reward_in_every_branch(self):
        self.assertPrints('''
            QUEST pick(GOLD n) REWARD SONG |<|
              HYDRA (n) |<|
                HEAD (1): BESTOW "one"; CHOP;
                HEAD (2):
                SLAIN: BESTOW "many";
              |>|
            |>|
            QUEST forever() REWARD GOLD |<| PROPHECY (BLESSED) |<| BESTOW 7; |>| |>|
            ''' + olympus('ECHO(pick(1) + pick(2) + pick(3) + forever());'), 'onemanymany7')

    def test_gold_fits_a_silver_parameter_and_reward(self):
        self.assertPrints('QUEST half(SILVER n) REWARD SILVER |<| TRIAL (n == 0) |<| BESTOW 0; |>| BESTOW n / 2; |>|\n'
            + olympus('ECHO(half(5)); ECHO(half(0));'), '2.5', '0.0')

    def test_a_quest_can_replace_a_built_in_one(self):
        self.assertPrints('QUEST length(GOLD n) REWARD GOLD |<| BESTOW n * 2; |>|\n'
            + olympus('ECHO(length(4));'), '8')


class ArrayAndChestTests(RunTestCase):

    def test_arrays_of_arrays(self):
        self.assertPrints(olympus('''
            GOLD m[2][3] = {{1, 2, 3}, {4}};
            m[1][2] = 9;
            ECHO(m[0][2] + m[1][0] + m[1][1] + m[1][2]);
            ECHO(length(m) + length(m[0]));
            GOLD deep[2][2][2] = {{{1, 2}, {3, 4}}, {{5, 6}, {7, 8}}};
            ECHO(deep[1][0][1]);
            GOLD size = 2;
            SONG names[size + 1];
            names[2] = "z"; ECHO(names[0] + names[2]);
            GOLD open[][2] = {{1, 2}, {3, 4}, {5, 6}};
            ECHO(length(open) + open[2][1]);
            '''), '16', '5', '6', 'z', '9')

    def test_an_address_is_worked_out_once(self):
        self.assertPrints('''
            GOLD calls;
            QUEST next() REWARD GOLD |<| calls += 1; BESTOW 0; |>|
            ''' + olympus('GOLD a[1]; a[next()] += 5; ECHO(a[0]); ECHO(calls);'), '5', '1')

    def test_chests(self):
        self.assertPrints('''
            CHEST Weapon |<| SONG name = "fist"; SILVER power = 1; |>|
            CHEST Hero |<|
              FATE alive = BLESSED;
              GOLD hp = 100;
              Weapon weapon;
              GOLD bag[3] = {7, 8};
              PANDORA SONG kind = "hero";
            |>|
            ''' + olympus('''
            Hero a, b;
            a.weapon.name = "spear"; a.weapon.power *= 2.5; a.bag[1] += 1; a.hp -= 1;
            ECHO(a.weapon.name + a.weapon.power + a.bag[1] + a.hp + a.alive + a.kind);
            ECHO(b.weapon.name + b.weapon.power + b.bag[1] + b.hp);
            Hero party[2];
            party[1].hp = 1;
            ECHO(party[0].hp + party[1].hp);
            Hero same = a;
            same.hp = 3;
            ECHO(a.hp); ECHO(same == a); ECHO(a == b); ECHO(a != NONE);
            '''), 'spear2.5999BLESSEDhero', 'fist1.08100', '101', '3',
            'BLESSED', 'CURSED', 'BLESSED')

    def test_names_that_the_runtime_uses_too(self):
        self.assertPrints('''
            CHEST block |<| GOLD heap = 1; |>|
            CHEST array |<| block main[1]; |>|
            GOLD heap = 2;
            QUEST main() REWARD GOLD |<| array echo; BESTOW echo.main[0].heap + heap; |>|
            ''' + olympus('ECHO(main());'), '3')

    def test_linked_chests(self):
        self.assertPrints('''
            CHEST Node |<| GOLD value; Node next = NONE; |>|
            QUEST push(Node head, GOLD value) REWARD Node |<|
              Node node; node.value = value; node.next = head; BESTOW node;
            |>|
            ''' + olympus('''
            Node head = NONE;
            CHRONO (GOLD i PAST 1 FUTURE 3) |<| head = push(head, i * i); |>|
            PROPHECY (head != NONE) |<| ECHO(head.value); head = head.next; |>|
            '''), '9', '4', '1')


class InputTests(RunTestCase):

    def test_offer(self):
        self.assertPrints(olympus('''
            GOLD g; SILVER s; SONG t; FATE f; GOLD a[2];
            OFFER(g); OFFER(s); OFFER(t); OFFER(f); OFFER(a[1]);
            ECHO(g + 1); ECHO(s); ECHO("<" + t + ">"); ECHO(f); ECHO(a[1]);
            '''), '8', '2.5', '<hi ñ>', 'BLESSED', '-3',
            inputs=['7', '2.5', 'hi ñ', 'BLESSED', '-3'])

    def test_offer_waits_for_input(self):
        answer = self.run_program(olympus('SONG a; ECHO("name?"); OFFER(a); ECHO(a);'))
        self.assertEqual((answer['output'], answer['error']), (['name?'], 'input needed'))

    def test_wrong_input(self):
        self.assertFails(olympus('GOLD g;\nOFFER(g);'), 'Expected a GOLD number but got "abc"', 3, ['abc'])
        self.assertFails(olympus('GOLD g; OFFER(g);'), 'GOLD number but got "1.5"', 2, ['1.5'])
        self.assertFails(olympus('GOLD g; OFFER(g);'), 'GOLD number but got ""', 2, [''])
        self.assertFails(olympus('GOLD g; OFFER(g);'), 'too big for GOLD', 2, ['9223372036854775808'])
        for bad in ('x', '1.', '.', '-', '1.2.3', '1 2', ''):
            self.assertFails(olympus('SILVER s; OFFER(s);'), 'Expected a SILVER number', 2, [bad])
        self.assertFails(olympus('FATE f; OFFER(f);'), 'Expected BLESSED or CURSED but got "yes"', 2, ['yes'])


class FailureTests(RunTestCase):

    def test_failures_say_what_and_where(self):
        chest = 'CHEST Box |<| Box inner = NONE; GOLD n; |>|\n'
        for body, message, line in (
                ('GOLD zero;\nECHO(1 / zero);', "Can't divide by zero", 3),
                ('GOLD zero;\nECHO(1 % zero);', "Can't divide by zero", 3),
                ('SILVER zero;\nECHO(1 / zero);', "Can't divide by zero", 3),
                ('GOLD a[3];\nGOLD i = 3;\nECHO(a[i]);', 'There is no item 3', 4),
                ('GOLD a[3];\na[-1] = 2;', 'There is no item -1', 3),
                ('SONG s = "abc";\nECHO(s[3]);', 'There is no item 3', 3),
                ('GOLD n = -2;\nGOLD a[n];', 'size of -2', 3),
                ('GOLD n = -2;\nECHO(2 ^ n);', 'negative power', 3),
                ('ECHO(toGold("4x"));', 'Expected a GOLD number but got "4x"', 2),
                ('ECHO(toGold(10.0 ^ 30));', '1.0e+30 is too big for GOLD', 2),
                ('GOLD d;\nCHRONO (GOLD i PAST 1 FUTURE 2 DAY d) |<| |>|', 'DAY is 0', 3)):
            with self.subTest(body):
                self.assertFails(olympus(body), message, line)
        self.assertFails(chest + olympus('Box b;\nb.inner.n = 1;'), 'This CHEST is NONE', 4)

    def test_endless_recursion(self):
        self.assertFails('QUEST f(GOLD n) REWARD GOLD |<| BESTOW f(n + 1) + 1; |>|\n'
            + olympus('ECHO(f(1));'), 'call itself forever', 0)

    def test_running_out_of_memory(self):
        self.assertFails(olympus('SONG s = "x"; PROPHECY (BLESSED) |<| s += s; |>|'), 'out of memory', 0)


class MemoryTests(RunTestCase):

    def test_memory_grows_when_needed(self):
        self.assertPrints(olympus('''
            GOLD a[100000];
            CHRONO (GOLD i PAST 0 FUTURE 99999) |<| a[i] = i; |>|
            GOLD sum;
            HERMES (GOLD n IN a) |<| sum += n; |>|
            ECHO(sum);
            '''), '4999950000')

    def test_echo_gives_its_memory_back(self):
        # Without that, this would need far more than the 256 MB there is.
        text = 'x' * 20000
        answer = self.run_program(olympus(f'''
            SONG s = "{text}";
            CHRONO (GOLD i PAST 1 FUTURE 20000) |<| ECHO(length(s + i) > 0); |>|
            '''))
        self.assertIsNone(answer['error'])
        self.assertEqual(len(answer['output']), 20000)
