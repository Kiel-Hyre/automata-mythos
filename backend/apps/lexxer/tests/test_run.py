"""
What programs do once they are compiled.
"""
from .runner import RunTestCase, olympus


PLUS = '''
QUEST plus(GOLD a, GOLD b) REWARD GOLD |<| BESTOW a + b; |>|
QUEST times(GOLD a, GOLD b) REWARD GOLD |<| BESTOW a * b; |>|
'''


class HeldQuestTests(RunTestCase):
    """A variable, a CHEST, a parameter or a REWARD can hold a QUEST."""

    def test_in_a_variable(self):
        self.assertPrints(
            'QUEST x() |<| ECHO("hi"); |>| QUEST y() |<| ECHO("bye"); |>|'
            + olympus('QUEST yow = x; yow(); QUEST other = yow; yow = y; yow(); other();'), 'hi', 'bye', 'hi')
        self.assertPrints(PLUS + 'PANDORA QUEST<GOLD> BEST = times; QUEST<GOLD> how = plus;'
            + olympus('''
                ECHO(how(2, 3)); how = BEST; ECHO(how(how(2, 3), 4));
                QUEST<GOLD> a = plus, b = times; ECHO(a(b(2, 5), b(1, 1)));'''), '5', '24', '11')

    def test_in_a_chest(self):
        self.assertPrints(PLUS + '''
            CHEST Maths |<| SONG name = "maths"; QUEST<GOLD> add = plus; QUEST<GOLD> multiply = times; |>|
            CHEST Box |<| Maths maths; Maths many[2]; |>|
            QUEST make() REWARD Maths |<| ECHO("made"); Maths m; m.add = times; BESTOW m; |>|
            ''' + olympus('''
                Maths m; ECHO(m.add(2, 3) + " " + m.multiply(2, 3));
                Maths copy = GEMINI(m); m.add = m.multiply; ECHO(m.add(2, 3) + " " + copy.add(2, 3));
                Box box; ECHO(box.maths.add(box.many[1].multiply(4, 5), 1));
                ECHO(make().add(5, 5));'''), '5 6', '6 5', '21', 'made', '25')

    def test_as_a_parameter_and_a_reward(self):
        self.assertPrints(PLUS + '''
            QUEST half(SILVER n) REWARD SILVER |<| BESTOW n / 2; |>|
            QUEST change(SILVER list[], QUEST<SILVER> how(SILVER n)) |<|
              CHRONO (GOLD i PAST 0 FUTURE 1) |<| list[i] = how(list[i]); |>| |>|
            QUEST pick(FATE add) REWARD QUEST<GOLD>(GOLD a, GOLD b) |<|
              TRIAL (add) |<| BESTOW plus; |>| BESTOW times; |>|
            QUEST twice(QUEST<GOLD> how(GOLD a, GOLD b)) REWARD GOLD |<| BESTOW how(how(2, 3), 3); |>|
            ''' + olympus('''
                SILVER list[] = {3, 5}; change(list, half); ECHO(list[0] + list[1]);
                QUEST<GOLD> how = pick(CURSED); ECHO(how(6, 7)); ECHO(twice(pick(BLESSED)));
                QUEST<QUEST<GOLD>(GOLD a, GOLD b)> choose = pick; how = choose(BLESSED); ECHO(how(6, 7));'''),
            '4.0', '42', '8', '13')

    def test_every_type_goes_in_and_out(self):
        self.assertPrints('''
            CHEST Hero |<| SONG name = "Ajax"; |>|
            QUEST rename(Hero hero, SONG names[], GOLD i) REWARD Hero |<| hero.name = names[i]; BESTOW hero; |>|
            QUEST split(SONG text) REWARD SONG[] |<| SONG out[] = {text + "1", text + "2"}; BESTOW out; |>|
            QUEST not(FATE f) REWARD FATE |<| BESTOW NOT f; |>|
            ''' + olympus('''
                QUEST<Hero> r = rename; QUEST<SONG[]> s = split; QUEST<FATE> n = not;
                Hero hero; ECHO(r(hero, s("Nestor"), 1).name + n(BLESSED)); ECHO(hero.name);'''),
            'Nestor2CURSED', 'Nestor2')

    def test_calls_in_calls(self):
        """What is already worked out has to survive the QUEST that is run."""
        self.assertPrints('''
            QUEST star(SONG a, SONG b) REWARD SONG |<| BESTOW a + "*" + b; |>|
            QUEST fold(QUEST<SONG> how(SONG a, SONG b), GOLD n) REWARD SONG |<|
              TRIAL (n == 0) |<| BESTOW "" + n; |>| BESTOW how(how("" + n, fold(how, n - 1)), "" + n); |>|
            ''' + olympus('ECHO(fold(star, 3));'), '3*2*1*0*1*2*3')


class GenericTests(RunTestCase):
    """QUEST show<T>(T x) is made again for every type that T gets."""

    def test_any_type(self):
        self.assertPrints(PLUS + '''
            CHEST Hero |<| GOLD hp = 3; |>|
            QUEST same<T>(T x) REWARD T |<| BESTOW x; |>|
            QUEST show<T>(T x) |<| T copy = same(x); ECHO(ORACLE(copy)); |>|
            ''' + olympus('''
                Hero h; GOLD a[2];
                show(5); show("hi"); show(2.5); show(BLESSED); show(h); show(a); show(plus); show(same(4));
                ECHO(same(h).hp + same(6)); same(a)[1] = 7; ECHO(a[1]);'''),
            'GOLD', 'SONG', 'SILVER', 'FATE', 'Hero', 'GOLD[]', 'QUEST<GOLD>(GOLD, GOLD)', 'GOLD', '9', '7')

    def test_arrays_and_quests(self):
        self.assertPrints('''
            SUMMON "basics";
            QUEST last<T>(T list[]) REWARD T |<| BESTOW list[MEASURE(list) - 1]; |>|
            QUEST swap<T>(T list[], GOLD a, GOLD b) |<| T keep = list[a]; list[a] = list[b]; list[b] = keep; |>|
            QUEST change<T, U>(T list[], U out[], QUEST<U> how(T x)) |<|
              CHRONO (GOLD i PAST 0 FUTURE MEASURE(list) - 1) |<| out[i] = how(list[i]); |>| |>|
            QUEST pair<T>(T a, T b) REWARD T[] |<| T both[] = {a, b}; BESTOW both; |>|
            QUEST biggest<T>(T a, T b) REWARD T |<| TRIAL (a > b) |<| BESTOW a; |>| BESTOW b; |>|
            QUEST text(GOLD n) REWARD SONG |<| BESTOW n + "!"; |>|
            ''' + olympus('''
                GOLD g[] = {4, 5, 9}; SONG s[3]; change(g, s, text); swap(s, 0, 2);
                ECHO(last(g)); ECHO(last(s) + s[0]); ECHO(pair("a", "b")[1] + pair(1, 2)[0]);
                ECHO(biggest(2, 3) + biggest("b", "a") + biggest(2.5, 1));
                ECHO(last(pair(pair(1, 2), pair(3, 4)))[0]);'''), '9', '4!9!', 'b1', '3b2.5', '3')

    def test_a_different_part_for_each_type(self):
        """ORACLE decides before the program runs, so the rest doesn't have to fit."""
        hero = 'CHEST Hero |<| SONG name = "Ajax"; |>| '
        calls = olympus('Hero h; ECHO(tell(4)); ECHO(tell(4.5)); ECHO(tell(h)); ECHO(tell("a"));')
        for body in (
            '''TRIAL (ORACLE(x) == "GOLD" OR ORACLE(x) == "SILVER") |<| BESTOW SONG(x / 2); |>|
               RETRIAL (NOT (ORACLE(x) != "Hero")) |<| BESTOW x.name; |>| VERDICT |<| BESTOW "?"; |>|''',
            '''HYDRA (ORACLE(x)) |<| HEAD ("GOLD"): HEAD ("SILVER"): BESTOW SONG(x / 2);
               HEAD ("Hero"): BESTOW x.name; SLAIN: BESTOW "?"; |>|''',
        ):
            with self.subTest(body):
                self.assertPrints(hero + 'QUEST tell<T>(T x) REWARD SONG |<|' + body + '|>|' + calls,
                    '2', '2.25', 'Ajax', '?')

    def test_quests_that_call_each_other(self):
        self.assertPrints('''
            QUEST count<T>(T x, GOLD n) REWARD SONG |<| TRIAL (n == 0) |<| BESTOW ""; |>| BESTOW next(x, n) + ORACLE(x)[0]; |>|
            QUEST next<U>(U x, GOLD n) REWARD SONG |<| BESTOW count(x, n - 1) + n; |>|
            ''' + olympus('ECHO(count(1, 3)); ECHO(count("", 2));'), '1G2G3G', '1S2S')


class OracleTests(RunTestCase):

    def test_the_type_of_a_value(self):
        self.assertPrints(PLUS + '''
            CHEST Hero |<| SILVER hp; QUEST<GOLD> hit = plus; |>|
            QUEST shout() REWARD SONG[] |<| ECHO("shout"); SONG all[2]; BESTOW all; |>|
            ''' + olympus('''
                GOLD x = 5; Hero h; Hero team[2][2]; Hero nobody = NONE;
                ECHO(ORACLE(x)); ECHO(ORACLE(x / 2.0)); ECHO(ORACLE("a")); ECHO(ORACLE(x > 1));
                ECHO(ORACLE(h) + ORACLE(h.hp) + ORACLE(team) + ORACLE(team[0][1]) + ORACLE(nobody) + ORACLE(NONE));
                ECHO(ORACLE(plus)); ECHO(ORACLE(h.hit)); ECHO(ORACLE(shout())); ECHO(ORACLE(ORACLE(x)));
                HYDRA (ORACLE(x)) |<| HEAD ("SONG"): ECHO("no"); CHOP; HEAD ("GOLD"): ECHO("yes"); CHOP; |>|'''),
            'GOLD', 'SILVER', 'SONG', 'FATE', 'HeroSILVERHero[][]HeroHeroNONE', 'QUEST<GOLD>(GOLD, GOLD)',
            'QUEST<GOLD>(GOLD, GOLD)', 'shout', 'SONG[]', 'SONG', 'yes')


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
            ('1.5 * 10.0 ^ 20', '1.5e+20'))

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
            ('SONG(FATE("BLESSED") AND BLESSED)', 'BLESSED'),
            ('FATE(CURSED)', 'CURSED'))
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
            ('GOLD("42") + 1', '43'),
            ('GOLD("  -42 ")', '-42'),
            ('GOLD("9223372036854775807")', '9223372036854775807'),
            ('GOLD(3.99)', '3'),
            ('GOLD(-3.99)', '-3'),
            ('SILVER("2.50") * 2', '5.0'),
            ('SILVER("-0.125")', '-0.125'),
            ('SILVER("7")', '7.0'),
            ('SILVER(7)', '7.0'),
            ('SONG(12) + 3', '123'),
            ('SONG(BLESSED)', 'BLESSED'))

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
            SONG tenths; CHRONO (SILVER s PAST 0.1 FUTURE 0.3 DAY 0.1) |<| tenths += s + " "; |>|
            CHRONO (SILVER s PAST 0.3 FUTURE 0.1 DAY -0.1) |<| tenths += s + " "; |>|
            CHRONO (SILVER s PAST 0 FUTURE 0.99 DAY 0.5) |<| tenths += s + " "; |>|
            ECHO(tenths);
            ECHO(i);
            '''), '1', '2', '3', '0.0', '0.5', '1.0', '0.1 0.2 0.3 0.3 0.2 0.1 0.0 0.5 ', '4')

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
                HEAD (2):
                HEAD (3): ECHO("two or three"); CHOP;
                SLAIN: ECHO("other");
              |>|
            |>|
            '''
        self.assertPrints(source + olympus('pick(1); pick(2); pick(3); pick(4);'),
            'one', 'two or three', 'two or three', 'other')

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

    def test_a_reward_of_every_type(self):
        self.assertPrints('''
            CHEST Hero |<| SONG name = "Ajax"; GOLD bag[2]; |>|
            QUEST gold() REWARD GOLD |<| BESTOW 1; |>|
            QUEST silver() REWARD SILVER |<| BESTOW 1.5; |>|
            QUEST song() REWARD SONG |<| BESTOW "one" + 1; |>|
            QUEST fate() REWARD FATE |<| BESTOW BLESSED; |>|
            QUEST hero() REWARD Hero |<| Hero h; BESTOW h; |>|
            QUEST golds() REWARD GOLD[] |<| GOLD a[] = {1, 2}; BESTOW a; |>|
            QUEST silvers() REWARD SILVER[] |<| SILVER a[] = {1, 2.5}; BESTOW a; |>|
            QUEST songs() REWARD SONG[] |<| SONG a[] = {"a" + 1, "b" + 2}; BESTOW a; |>|
            QUEST fates() REWARD FATE[] |<| FATE a[] = {CURSED, BLESSED}; BESTOW a; |>|
            QUEST heroes(GOLD size) REWARD Hero[] |<|
              Hero team[size];
              CHRONO (GOLD i PAST 0 FUTURE size - 1) |<| team[i].name += i; team[i].bag[1] = i; |>|
              BESTOW team;
            |>|
            QUEST grid() REWARD GOLD[][] |<| GOLD a[2][2] = {{1, 2}, {3, 4}}; BESTOW a; |>|
            QUEST teams() REWARD Hero[][] |<| Hero a[2][2]; a[1][0].name = "Nestor"; BESTOW a; |>|
            ''' + olympus('''
            ECHO(gold() + " " + silver() + " " + song() + " " + fate() + " " + hero().name);
            ECHO(golds()[1] + " " + silvers()[1] + " " + songs()[1] + " " + fates()[1] + " " + heroes(3)[2].name);
            ECHO(grid()[1][0] + " " + teams()[1][0].name + " " + heroes(2)[1].bag[1]);
            Hero team[] = heroes(2);
            HERMES (Hero h IN team) |<| ECHO(h.name); |>|
            GOLD row[] = grid()[1];
            ECHO(row[1]);
            '''), '1 1.5 one1 BLESSED Ajax', '2 2.5 b2 BLESSED Ajax2', '3 Nestor 1', 'Ajax0', 'Ajax1', '4')

    def test_using_a_whole_array_from_a_quest(self):
        self.assertPrints('''
            SUMMON "basics";
            QUEST upTo(GOLD n) REWARD GOLD[] |<|
              ECHO("make " + n);
              GOLD a[n];
              CHRONO (GOLD i PAST 0 FUTURE n - 1) |<| a[i] = i + 1; |>|
              BESTOW a;
            |>|
            QUEST same(GOLD a[]) REWARD GOLD[] |<| BESTOW a; |>|
            QUEST joined(SONG a[], SONG b[]) REWARD SONG[] |<|
              SONG all[MEASURE(a) + MEASURE(b)];
              CHRONO (GOLD i PAST 0 FUTURE MEASURE(a) - 1) |<| all[i] = a[i]; |>|
              CHRONO (GOLD i PAST 0 FUTURE MEASURE(b) - 1) |<| all[MEASURE(a) + i] = b[i]; |>|
              BESTOW all;
            |>|
            QUEST line(GOLD from, GOLD to) REWARD SONG[] |<|
              SONG one[] = {"n" + from};
              TRIAL (from == to) |<| BESTOW one; |>|
              BESTOW joined(line(from, (from + to) / 2), line((from + to) / 2 + 1, to));
            |>|
            ''' + olympus('''
            GOLD total;
            HERMES (GOLD n IN upTo(3)) |<| total += n; |>|
            ECHO(total + " " + MEASURE(upTo(0)));
            GOLD a[] = upTo(2);
            same(a)[0] = 50;
            GEMINI(same(a))[1] = 60;
            ECHO(a[0] + " " + a[1]);
            SONG s; HERMES (SONG part IN line(1, 9)) |<| s += part; |>| ECHO(s);
            '''), 'make 3', 'make 0', '6 0', 'make 2', '50 2', 'n1n2n3n4n5n6n7n8n9')
        self.assertFails('QUEST f() REWARD GOLD[] |<| GOLD a[2]; BESTOW a; |>|\n' + olympus('ECHO(f()[2]);'),
            'no item 2', 3)

    def test_a_quest_can_replace_a_built_in_one(self):
        self.assertPrints('QUEST MEASURE(GOLD n) REWARD GOLD |<| BESTOW n * 2; |>|\n'
            + olympus('ECHO(MEASURE(4));'), '8')


class ArrayAndChestTests(RunTestCase):

    def test_arrays_of_arrays(self):
        self.assertPrints(olympus('''
            GOLD m[2][3] = {{1, 2, 3}, {4}};
            m[1][2] = 9;
            ECHO(m[0][2] + m[1][0] + m[1][1] + m[1][2]);
            ECHO(MEASURE(m) + MEASURE(m[0]));
            GOLD deep[2][2][2] = {{{1, 2}, {3, 4}}, {{5, 6}, {7, 8}}};
            ECHO(deep[1][0][1]);
            GOLD size = 2;
            SONG names[size + 1];
            names[2] = "z"; ECHO(names[0] + names[2]);
            GOLD open[][2] = {{1, 2}, {3, 4}, {5, 6}};
            ECHO(MEASURE(open) + open[2][1]);
            ''', 'basics'), '16', '5', '6', 'z', '9')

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


class GeminiTests(RunTestCase):

    chests = '''
        CHEST Weapon |<| SONG name = "sword"; |>|
        CHEST Hero |<|
          SONG name; GOLD hp = 100; Weapon weapon; Hero friend = NONE; GOLD bag[2]; SILVER speed = 1.5;
        |>|
        '''

    def test_a_chest_with_everything_in_it(self):
        self.assertPrints(self.chests + '''
            QUEST show(Hero h) |<|
              ECHO(h.name + " " + h.hp + " " + h.weapon.name + " " + h.bag[0] + h.bag[1] + " " + h.speed);
            |>|
            ''' + olympus('''
            Hero ajax; ajax.name = "Ajax " + 1; ajax.weapon.name = "axe"; ajax.bag[1] = 7;
            Hero second = GEMINI(ajax);
            show(second); ECHO(second == ajax); ECHO(second.weapon == ajax.weapon);
            second.name += "!"; second.hp = 1; second.weapon.name = "bow"; second.bag[1] = 8; second.speed = 2;
            show(ajax); show(second);
            ajax.weapon.name = "none"; ajax.bag[0] = 9;
            show(second);
            Weapon plain = GEMINI(ajax.weapon); plain.name = "club"; ECHO(ajax.weapon.name + plain.name);
            '''), 'Ajax 1 100 axe 07 1.5', 'CURSED', 'CURSED', 'Ajax 1 100 axe 07 1.5',
            'Ajax 1! 1 bow 08 2.0', 'Ajax 1! 1 bow 08 2.0', 'noneclub')

    def test_circles_and_shared_parts_keep_their_shape(self):
        self.assertPrints(self.chests + olympus('''
            Hero a, b; a.friend = b; b.friend = a; b.weapon = a.weapon;
            Hero twin = GEMINI(a);
            ECHO(twin.friend.friend == twin); ECHO(twin.friend == b); ECHO(twin.weapon == twin.friend.weapon);
            twin.weapon.name = "both"; ECHO(twin.friend.weapon.name + a.weapon.name);
            Hero alone; alone.friend = alone; Hero other = GEMINI(alone); ECHO(other.friend == other);
            Hero third = GEMINI(a); ECHO(third == twin); ECHO(third.weapon.name);
            Hero twice = GEMINI(GEMINI(a)); ECHO(twice.friend.friend == twice);
            '''), 'BLESSED', 'CURSED', 'BLESSED', 'bothsword', 'BLESSED', 'CURSED', 'sword', 'BLESSED')

    def test_arrays(self):
        self.assertPrints(self.chests + olympus('''
            GOLD a[] = {1, 2, 3}; GOLD b[] = GEMINI(a); GOLD same[] = a;
            b[0] = 7; same[1] = 8;
            ECHO(a[0] + " " + a[1] + " " + b[0] + " " + b[1] + " " + MEASURE(b));
            GOLD grid[2][3]; GOLD copy[][] = GEMINI(grid); copy[1][2] = 5; grid[0] = GEMINI(copy[1]); copy[1][2] = 6;
            ECHO(grid[1][2] + " " + grid[0][2] + " " + copy[1][2]);
            SONG words[] = {"a" + 1, "b", ""}; SONG more[] = GEMINI(words); more[0] += "x"; ECHO(words[0] + more[0] + more[1]);
            Hero party[2]; Hero others[] = GEMINI(party); others[1].hp = 5; ECHO(party[1].hp + " " + others[1].hp);
            GOLD none[0]; GOLD empty[] = GEMINI(none); ECHO(MEASURE(empty));
            FATE flags[] = {BLESSED, CURSED, BLESSED}; FATE f[] = GEMINI(flags); f[0] = CURSED; ECHO(flags[0] AND f[2]);
            SILVER half[] = {0.5}; SILVER h[] = GEMINI(half); h[0] += 1; ECHO(half[0] + h[0]);
            ''', 'basics'), '1 8 7 2 3', '0 5 6', 'a1a1xb', '100 5', '0', 'BLESSED', '2.0')

    def test_everywhere_a_value_can_be(self):
        self.assertPrints(self.chests + '''
            PANDORA GOLD START[] = {5, 6};
            GOLD board[] = GEMINI(START);
            Hero nobody = NONE;
            CHEST Game |<| GOLD tiles[] = GEMINI(START); Hero player = GEMINI(nobody); |>|
            QUEST hurt(Hero h) REWARD Hero |<| h.hp -= 1; BESTOW h; |>|
            QUEST sum(GOLD n[]) REWARD GOLD |<| n[0] += n[1]; BESTOW n[0]; |>|
            ''' + olympus('''
            board[0] += 1; ECHO(board[0] + " " + START[0]);
            Game game; game.tiles[1] = 0; ECHO(game.tiles[0] + game.tiles[1] + START[1]); ECHO(game.player == NONE);
            Hero ajax; ECHO(hurt(GEMINI(ajax)).hp + " " + ajax.hp); ECHO(GEMINI(hurt(ajax)).hp);
            ECHO(sum(GEMINI(board)) + " " + board[0] + " " + sum(GEMINI(board)));
            HERMES (GOLD n IN GEMINI(board)) |<| board[1] = 0; ECHO(n); |>|
            ECHO(GEMINI(ajax).weapon.name);
            '''), '6 5', '11', 'BLESSED', '99 100', '99', '12 6 12', '6', '6', 'sword')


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
                ('ECHO(GOLD("4x"));', 'Expected a GOLD number but got "4x"', 2),
                ('ECHO(GOLD(10.0 ^ 30));', '1.0e+30 is too big for GOLD', 2),
                ('GOLD d;\nCHRONO (GOLD i PAST 1 FUTURE 2 DAY d) |<| |>|', 'DAY is too small', 3)):
            with self.subTest(body):
                self.assertFails(olympus(body), message, line)
        self.assertFails(chest + olympus('Box b;\nb.inner.n = 1;'), 'This CHEST is NONE', 4)

    def test_endless_recursion(self):
        self.assertFails('QUEST f(GOLD n) REWARD GOLD |<| BESTOW f(n + 1) + 1; |>|\n'
            + olympus('ECHO(f(1));'), 'call itself forever', 0)

    def test_running_out_of_memory(self):
        self.assertFails(olympus('SONG s = "x"; PROPHECY (BLESSED) |<| s += s; |>|'), 'out of memory', 0)
