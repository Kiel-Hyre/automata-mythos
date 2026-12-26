"""
Memory is given back while a program runs. A mistake there only shows when the
collector happens to run at the wrong time, so here it runs all the time.
"""
import unittest
from unittest.mock import patch

from backend.apps.lexxer.generate.myth import runtime
from backend.apps.lexxer.generate.myth.compiler import compile_source

from . import test_examples, test_run, test_safety, test_summon
from .runner import RunTestCase, olympus

# Collect at every chance, and write over the memory that is given back, so
# that using it after that can't go unnoticed.
STRESSED = runtime.SOURCE.replace('''
  call $next_budget
''', '''
  i32.const 0
  i32.mul
''').replace('''
        ;; the tests write over it here
''', '''
        local.get $at
        i32.const 8
        i32.add
        i32.const 170
        local.get $size
        i32.const 8
        i32.sub
        memory.fill
''')


class Stressed:

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for name, value in (
            ('runtime.SOURCE', STRESSED), ('codegen.COLLECT_EVERY', 0),
            # It turns "a" + 1 into a text that is never given back
            ('compiler.optimize', lambda tree: ''),
        ):
            patcher = patch(f'backend.apps.lexxer.generate.myth.{name}', value)
            patcher.start()
            cls.addClassCleanup(patcher.stop)


# Every other test that runs programs, once more
for module in (test_run, test_safety, test_summon, test_examples):
    for name, case in list(vars(module).items()):
        if isinstance(case, type) and issubclass(case, RunTestCase) and case is not RunTestCase:
            globals()['Stressed' + name] = type('Stressed' + name, (Stressed, case), {})
del module, name, case


class MemoryTests(RunTestCase):

    def test_memory_grows_when_needed(self):
        self.assertPrints(olympus('''
            GOLD a[100000];
            CHRONO (GOLD i PAST 0 FUTURE 99999) |<| a[i] = i; |>|
            GOLD sum;
            HERMES (GOLD n IN a) |<| sum += n; |>|
            ECHO(sum);
            '''), '4999950000')

    def test_what_is_not_used_comes_back(self):
        # Each of these hands out gigabytes, and there is only 256 MB.
        for body in [
            f'SONG s = "{"x" * 20000}"; CHRONO (GOLD i PAST 1 FUTURE 100000) |<| last = s + i; |>|',
            'CHRONO (GOLD i PAST 1 FUTURE 100000) |<| last += "x"; |>|',
            'CHRONO (GOLD i PAST 1 FUTURE 300) |<| GOLD a[1000000 + i]; a[i] = i; |>|',
            'CHRONO (GOLD i PAST 1 FUTURE 300) |<| Pair p[1000][20]; last = p[0][1].name; |>|',
            'CHRONO (GOLD i PAST 1 FUTURE 300) |<| GOLD a[1000000]; tiny(10); |>|',
            'tiny(20000000);',
        ]:
            with self.subTest(body[-60:]):
                answer = self.run_program('''
                    CHEST Pair |<| Pair other = NONE; GOLD big[20]; SONG name = "a" + 1; |>|
                    SONG last;
                    QUEST tiny(GOLD times) |<|
                      CHRONO (GOLD i PAST 1 FUTURE times) |<| last = "" + i; |>|
                    |>|
                    ''' + olympus(body + ' ECHO("done");'))
                self.assertEqual((answer['error'], answer['output']), (None, ['done']))

    def test_what_is_used_stays(self):
        self.assertPrints('''
            CHEST Node |<| GOLD number; Node next = NONE; Node back = NONE; SONG name; |>|
            QUEST make(GOLD number, Node next) REWARD Node |<|
              Node node; node.number = number; node.next = next; node.name = "n" + number;
              TRIAL (next != NONE) |<| next.back = node; |>|
              BESTOW node;
            |>|
            ''' + olympus('''
            Node list = NONE;
            CHRONO (GOLD i PAST 1 FUTURE 300000) |<| list = make(i, list); |>|
            GOLD sum; GOLD wrong; Node last = NONE;
            CHRONO (GOLD round PAST 1 FUTURE 5) |<|
              Node node = list;
              PROPHECY (node != NONE) |<|
                sum += node.number;
                TRIAL (node.name != "n" + node.number OR node.back != last) |<| wrong += 1; |>|
                last = node;
                node = node.next;
              |>|
              last = NONE;
            |>|
            ECHO(sum + " " + wrong);
            '''), '225000750000 0')

    def test_a_million_twins(self):
        self.assertPrints('CHEST Node |<| GOLD value; Node next = NONE; Node back = NONE; |>|\n' + olympus('''
            Node first; Node last = first;
            CHRONO (GOLD i PAST 1 FUTURE 1000000) |<|
              Node node; node.value = i; node.back = last; last.next = node; last = node;
            |>|
            Node other = GEMINI(first); GOLD sum; GOLD wrong;
            PROPHECY (other.next != NONE) |<|
              TRIAL (other.next.back != other) |<| wrong += 1; |>|
              other = other.next; sum += other.value;
            |>|
            ECHO(sum + " " + wrong); ECHO(other == last);
            GOLD big[1000000]; GOLD copy[0];
            CHRONO (GOLD i PAST 1 FUTURE 100) |<| big[i] = i; copy = GEMINI(big); |>|
            ECHO(copy[100] + copy[99]);
            '''), '500000500000 0', 'CURSED', '199')

    def test_too_much_that_is_used(self):
        self.assertFails(olympus('SONG s = "x"; CHRONO (GOLD i PAST 1 FUTURE 40) |<| s += s; |>|'),
            'ran out of memory', 0)

    def test_what_only_the_stack_has(self):
        """Values that a QUEST loses for everyone else, while they are in use."""
        class Case(Stressed, RunTestCase):
            pass
        Case.setUpClass()
        self.addCleanup(Case.doClassCleanups)
        case = Case()
        case.assertPrints('''
            CHEST Box |<| SONG name = "box " + 1; GOLD size = swap(1); SONG tags[2]; |>|
            SONG text; SONG words[0]; Box box = NONE; GOLD count;
            QUEST swap(GOLD number) REWARD GOLD |<|
              text = "new " + number; SONG fresh[2] = {"x" + number, "y" + number};
              words = fresh; TRIAL (number > 1) |<| box = NONE; |>|
              CHRONO (GOLD i PAST 1 FUTURE 5) |<| SONG junk = "junk " + i; TRIAL (junk != "") |<| count += 1; |>| |>|
              BESTOW number;
            |>|
            QUEST name(GOLD number) REWARD SONG |<| BESTOW "name " + swap(number); |>|
            QUEST rename() REWARD SONG |<| box.name = "z" + 1; swap(1); BESTOW "!" + box.name; |>|
            QUEST three(SONG a, SONG b, SONG c) REWARD SONG |<|
              swap(9); BESTOW a + "," + b + "," + c;
            |>|
            QUEST start() |<|
              Box fresh; box = fresh; box.name = "box " + 2;
              SONG first[2] = {"old " + 0, "old " + 1}; words = first; text = "text " + 1;
            |>|
            ''' + olympus('''
            start(); ECHO(text + name(2) + text);
            start(); ECHO(words[0] + swap(2) + words[0]);
            start(); ECHO(words[swap(1)]);
            start(); ECHO(three(text, name(3), words[0]));
            start(); words[swap(1)] = "s" + swap(2); ECHO(words[1]);
            start(); SONG keep[0]; keep = words; keep[1] += swap(2); ECHO(keep[1]);
            start(); text += name(4); ECHO(text);
            start(); box.name = "changed " + swap(2); ECHO(box == NONE);
            start(); box.size += swap(2); ECHO(box == NONE);
            start(); box.name += rename(); ECHO(box.name);
            start(); ECHO(text == name(2)); ECHO(text[swap(2)]);
            start(); HERMES (SONG w IN words) |<| swap(2); ECHO(w); |>|
            start(); HYDRA (text) |<| HEAD (name(2)): ECHO("no"); CHOP; HEAD ("text 1"): ECHO("yes"); CHOP;
              SLAIN: ECHO("no"); |>|
            start(); SONG many[2][2] = {{"a" + swap(2), "b" + swap(3)}, {name(4), name(5)}};
            CHRONO (GOLD i PAST 0 FUTURE 1) |<| HERMES (SONG item IN many[i]) |<| swap(2); ECHO(item); |>| |>|
            start(); ECHO(three(GEMINI(box).name, name(3), GEMINI(words)[1]));
            start(); Box twin = GEMINI(box); box = NONE; swap(2); ECHO(twin.name + twin.tags[0]);
            Box boxes[3]; swap(2); HERMES (Box b IN boxes) |<| swap(2); ECHO(b.name + b.size); |>|
            '''),
            'text 1name 2new 2', 'old 02x2', 'old 1', 'text 1,name 3,x3', 'y2', 'old 12',
            'text 1name 4', 'BLESSED', 'BLESSED', 'box 2!z1', 'CURSED', 'w', 'old 0', 'old 1', 'yes',
            'a2', 'b3', 'name 4', 'name 5', 'box 2,name 3,y3', 'box 2',
            'box 11', 'box 11', 'box 11')

    def test_only_when_it_is_needed(self):
        for body, needed in [
            ('ECHO("a" + OFFERED);', False), ('CHRONO (GOLD i PAST 1 FUTURE 9) |<| x += i; |>|', False),
            ('CHRONO (GOLD i PAST 1 FUTURE 9) |<| ECHO(i); |>|', True),
        ]:
            wat = compile_source('GOLD x; PANDORA GOLD OFFERED = 1;' + olympus(body)).wat
            self.assertEqual('$collect' in wat, needed, body)
            self.assertNotIn('$enter', wat)

