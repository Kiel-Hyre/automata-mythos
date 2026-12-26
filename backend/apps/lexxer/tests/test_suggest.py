import json
import re
import subprocess
import unittest
from pathlib import Path

from myth.lex import reserved_words
from myth.library import LIBRARY, NATIVE

from myth.tests.runner import NODE

PROGRAM = '''\
?? Cerberus isn't a name
CHEST Hero |<| SONG name; GOLD cunning = LEAST(1, cost), age; |>|
GOLD cost = 1, coins[2] = {1, copy};
PANDORA SONG CITY = "Corinth";
?? Gets a hero
?? up a cliff.
QUEST climb(Hero champion, GOLD cliff[]) |<| |>|
QUEST rest() |<| |>|
OLYMPUS |<|
  CHRONO (GOLD count PAST 1 FUTURE 3) |<| |>|
  '''
GODS = '''\
SUMMON "titans";
?? QUEST fake(GOLD a)
CHEST God |<| SONG domain; |>|
GOLD zeal;
?? Zaps someone.
QUEST zap(God who,
  GOLD volts) |<| GOLD zeta; |>|
OLYMPUS |<| GOLD zest; |>|
'''
WORDS = {*reserved_words, 'BLESSED', 'CURSED'}
FILES = {**LIBRARY, 'gods': GODS, 'titans': 'GOLD zoom;'}


@unittest.skipUnless(NODE, 'Node.js is needed to try the suggestions')
class SuggestTests(unittest.TestCase):

    def ask(self, *questions):
        lines = ''.join(json.dumps(question) + '\n' for question in questions)
        answer = subprocess.run(
            [NODE, str(Path(__file__).with_name('suggest.mjs'))], input=lines,
            capture_output=True, encoding='utf-8', timeout=30, check=True)
        return [json.loads(line) for line in answer.stdout.splitlines()]

    def assertSuggests(self, cases, program=PROGRAM):
        answers = self.ask(*(
            ['suggest', program + typed, '\n|>|\n', FILES] for typed in cases))
        for (typed, expected), answer in zip(cases.items(), answers, strict=True):
            with self.subTest(typed):
                self.assertEqual([option['text'] for option in answer['options']
                    if 'summon' not in option], expected)  # see test_what_is_not_summoned_yet

    def test_words_are_those_of_the_compiler(self):
        words, native, parentheses = self.ask(['WORDS'], ['NATIVE'], ['PARENTHESES'])
        self.assertEqual(sorted(words), sorted([*reserved_words, 'BLESSED', 'CURSED']))
        self.assertEqual(sorted(native), sorted(NATIVE))
        grammar = (Path(__file__).resolve().parents[4] / 'myth/syn.py').read_text(encoding='utf-8')
        self.assertEqual(set(parentheses),
            set(re.findall(r'(\w+) OPPAR', grammar)) - {'ID', 'QUEST', 'gives', 'GT_OP'})

    def test_suggestions(self):
        self.assertSuggests({
            'A': ['AND', 'AS'],
            'a': ['AND', 'AS'],
            'C': ['CHEST', 'CHOP', 'CHRONO', 'CITY', 'CURSED',
                'champion', 'cliff', 'climb', 'coins', 'cost', 'count'],
            'co': ['coins', 'cost', 'count'],
            'IN': [],  # there is nothing left to add
            'ECHO(h': ['HEAD', 'HERMES', 'HYDRA', 'Hero'],
            'ECHO("a?? \\"" + r': ['rest', 'RETRIAL', 'REWARD'],
            # Fields, but only behind a dot
            'h.': ['age', 'cunning', 'name'],
            'h.c': ['cunning'],
            'heroes[1].n': ['name'],
            'ag': [],
            # Nothing to suggest
            '': [], '1': [], '1.': [], '1.5 + 2.': [],
            '?? a': [], 'ECHO("a': [], 'ECHO("a") ?? "s" a': [],
            # A new name
            'GOLD s': [], 'Hero h': [], 'QUEST l': [], 'HERMES (SONG c': [],
            'HERMES (SONG c I': ['IN'],
        })

    def test_other_files(self):
        self.assertSuggests({
            'z': ['zap', 'zeal'],  # not what is inside its blocks, or in titans
            'G': ['GEMINI', 'GOLD', 'God', 'gift'],
            'God g': [], 'x.d': ['domain'], 'M': [],
        }, 'SUMMON "gods"; GOLD gift;\nOLYMPUS |<|\n  ')
        self.assertSuggests({'M': ['MEASURE'], 'SO': ['SONG', 'SORT'], 'T': ['TOTAL', 'TRIAL']},
            'SUMMON "basics";\nOLYMPUS |<|\n  ')
        self.assertSuggests({'"': [*sorted(LIBRARY)[:1], 'gods', *sorted(LIBRARY)[1:], 'titans'],
            '"std.f': ['std.files'], '"g': ['gods'], '"gods': [], '"x': []},
            'SUMMON ')
        self.assertSuggests({'z': []}, '?? SUMMON "gods";\n')

    def test_what_is_not_summoned_yet(self):
        files = {
            **LIBRARY, 'party': 'SUMMON "basics"; CHEST Hero |<| SONG hero_name; |>|\n'
                'PANDORA GOLD HOPE = 1; QUEST hit(GOLD hurt) |<| GOLD hidden; |>|',
            'program': 'QUEST hidden() |<| |>| OLYMPUS |<| |>|',
            'needs_us': 'SUMMON "main"; QUEST hidden() |<| |>|',
            'circle': 'SUMMON "needs_us"; QUEST hidden() |<| |>|'}

        def options(before):
            answer, = self.ask(['suggest', before, '; |>|', files])
            return [(o['text'], o.get('summon')) for o in answer['options'] if o['text'] not in WORDS]

        self.assertEqual(options('OLYMPUS |<| h'),
            [('std.json.has', 'std.json'), ('HOPE', 'party'), ('Hero', 'party'), ('hit', 'party')])
        self.assertEqual(options('OLYMPUS |<| hit'), [('hit', 'party')])
        self.assertEqual(options('OLYMPUS |<| MEAS'), [('MEASURE', 'basics')])
        self.assertEqual(options('SUMMON "party"; OLYMPUS |<| h'),
            [('hit', None), ('HOPE', None), ('Hero', None), ('std.json.has', 'std.json')])
        self.assertEqual(options('QUEST hit() |<| |>| OLYMPUS |<| hi'), [('hit', None)])
        self.assertEqual(options('OLYMPUS |<| x.h'), [])

    def test_a_short_name(self):
        program = 'SUMMON "gods" AS g; SUMMON "basics" AS b;\nOLYMPUS |<|\n  g.God zeus; '
        self.assertSuggests({
            'g.': ['God', 'zap', 'zeal'], 'g.z': ['zap', 'zeal'], 'g.God a': [], 'g': ['g', 'GEMINI', 'GOLD'],
            'z': ['zeus'], 'zeus.': ['domain'], 'zeus.g': [], 'b.M': ['MEASURE'], 'b.SO': ['SORT'],
        }, program)
        self.assertSuggests({'': [], 'a': []}, 'SUMMON "gods" AS ')
        help, measure, none = self.ask(*(['parameterHelp', program + typed, '', FILES]
            for typed in ('g.zap(zeus, ', 'b.MEASURE(', 'zap(')))
        self.assertEqual((help['parameters'], help['active']), (['God who', 'GOLD volts'], 1))
        self.assertEqual((measure['parameters'], none), (['SONG or array'], None))

    def test_folders(self):
        files = {'std.files': '?? a\nQUEST read(SONG path) REWARD SONG;\n?? b\nQUEST remove(SONG path);\nQUEST rest();', 'a.b.sea': GODS}

        def options(before):
            answer, = self.ask(['suggest', before, '; |>|', files])
            return [(o['text'], o.get('summon')) for o in answer['options'] if o['text'] not in WORDS]

        summoned = 'SUMMON "std.files"; SUMMON "a/b/sea.myth"; OLYMPUS |<| a.b.sea.God zeus; '
        for before, expected in {
            'OLYMPUS |<| st': [('std', None)], 'OLYMPUS |<| std.': [('files', None)], 'OLYMPUS |<| a.': [('b', None)],
            'OLYMPUS |<| std.files.r': [('read', 'std.files'), ('remove', 'std.files')],
            'OLYMPUS |<| rea': [('std.files.read', 'std.files')],
            summoned + 'std.files.r': [('read', None), ('remove', None)], summoned + 'rea': [],
            summoned + 'std . files.rem': [('remove', None)], summoned + 'a.b.sea.G': [('God', None)],
            summoned + 'ze': [('zeus', None)], summoned + 'zeus.d': [('domain', None)], summoned + 'std.f': [('files', None)],
        }.items():
            with self.subTest(before):
                self.assertEqual(options(before), expected)
        help, = self.ask(['parameterHelp', summoned + 'std.files.read(', '', files])
        self.assertEqual((help['parameters'], help['name']), (['SONG path'], 'read'))

    def test_block_comments(self):
        program = '?* QUEST fake() SUMMON "gods";\n GOLD hidden; *?\n?* Climbs\n   up. *?\nQUEST climb(GOLD height) |<| |>|\n'
        self.assertSuggests({'hi': [], 'f': ['FATE', 'FUTURE'], 'z': [], 'cl': ['climb'], '?* c': [], '?* a *? cl': ['climb'],
            '?*\n c': []}, program + 'OLYMPUS |<| ')
        help, none = self.ask(*(['parameterHelp', program + typed, '', FILES] for typed in ('climb(', '?* climb(')))
        self.assertEqual((help['detail'], none), ('Climbs up.', None))

    def test_held_quests(self):
        program = PROGRAM.replace('OLYMPUS', '''CHEST Kit |<| QUEST tool = climb; |>|
            QUEST go(QUEST<GOLD> how(GOLD volume, SONG tone), GOLD far) REWARD QUEST<GOLD>(GOLD vast) |<| |>|
            OLYMPUS''') + 'QUEST yonder = rest; QUEST<QUEST<GOLD>(GOLD vain)> yes = go; Kit kit; '
        self.assertSuggests({'y': ['yes', 'yonder'], 'v': ['VERDICT'], 'kit.': ['age', 'cunning', 'name', 'tool'],
            'ho': ['how'], 'QUEST<GOLD> n': [], 'QUEST<GO': ['GOLD', 'go']}, program)
        cases = {
            'yonder(': [], 'kit.tool(': ['Hero champion', 'GOLD cliff[]'], 'how(': ['GOLD volume', 'SONG tone'],
            'yes(': ['QUEST<GOLD> how(GOLD volume, SONG tone)', 'GOLD far'], 'tool(': None,
            'QUEST<GOLD> how(': None}
        answers = self.ask(*(['parameterHelp', program + typed, '', FILES] for typed in cases))
        self.assertEqual([answer and answer['parameters'] for answer in answers], list(cases.values()))

    def test_generics(self):
        program = '?? Shows it\nQUEST show<Thing, U>(Thing item, U unit) |<| Thing thirst; '
        self.assertSuggests({'Th': ['Thing', 'thirst'], 'i': ['item', 'IN'], 'Thing n': [], 'U': ['U', 'unit']}, program)
        help, none = self.ask(*(['parameterHelp', program + typed, '', FILES] for typed in ('show(1, ', 'QUEST a<T>(')))
        self.assertEqual((help['parameters'], help['detail'], none), (['Thing item', 'U unit'], 'Shows it', None))
        answer, = self.ask(['suggest', 'SUMMON "lib"; OLYMPUS |<| T', '', {'lib': 'QUEST f<Thing>(Thing a) |<| |>|'}])
        self.assertEqual([option['text'] for option in answer['options']], ['TRIAL'])

    def test_where_a_summon_goes(self):
        cases = {
            '': 0, 'OLYMPUS |<|\n|>|': 0, '?? hi\nGOLD x;': 0, 'SUMMON "a";\nGOLD x;': 1,
            '?? hi\nSUMMON "a";\n\n  SUMMON "b";\nOLYMPUS |<|\nSUMMON "c";': 4}
        self.assertEqual(self.ask(*(['lineForSummon', source] for source in cases)),
            list(cases.values()))

    def test_the_word_itself_is_not_a_suggestion(self):
        answers = self.ask(['suggest', 'OLYMPUS |<| co', 'unt; |>|'],
            ['suggest', 'GOLD count; co', 'unt; |>|'])
        self.assertEqual([len(answer['options']) for answer in answers], [0, 1])

    def test_names_that_javascript_also_has(self):
        program = ('SUMMON "constructor"; CHEST A |<| GOLD constructor, toString; |>|\n'
            'CHEST B |<| GOLD constructor; |>| QUEST valueOf() |<| |>| OLYMPUS |<| ')
        self.assertSuggests({'a.to': ['toString'], 'val': ['valueOf']}, program)
        fields, help, other = self.ask(
            ['suggest', program + 'a.con', '', {}], ['parameterHelp', program + 'valueOf(', '', {}],
            ['parameterHelp', program + 'constructor(', '', {}])
        self.assertEqual(fields['options'], [{'text': 'constructor', 'detail': 'in A, B'}])
        self.assertEqual((help['parameters'], other), ([], None))

    def test_the_file_that_run_starts_with(self):
        files = {
            'other': 'SUMMON "nowhere"; OLYMPUS |<| |>|', 'gods': GODS, 'titans': '?? OLYMPUS',
            'lonely': 'SUMMON "lonely";', 'middle': 'SUMMON "low";', 'low': 'SUMMON "middle";',
            'play': 'SUMMON "middle.myth"; OLYMPUS |<| |>|'}
        expected = {'other': 'other', 'gods': 'gods', 'titans': 'gods', 'lonely': 'lonely',
            'middle': 'play', 'low': 'play', 'play': 'play'}
        self.assertEqual(self.ask(*(['mainFile', name, files] for name in expected)),
            list(expected.values()))

    def test_parameters(self):
        cases = {
            'climb(': ('climb', ['Hero champion', 'GOLD cliff[]'], 0, 'Gets a hero up a cliff.'),
            'climb(h, ': ('climb', ['Hero champion', 'GOLD cliff[]'], 1, 'Gets a hero up a cliff.'),
            'climb(f(1, 2), a[1': None,
            'climb(f(1, 2), "a, (b", ': ('climb', ['Hero champion', 'GOLD cliff[]'], 2,
                'Gets a hero up a cliff.'),
            'climb("a, (': ('climb', ['Hero champion', 'GOLD cliff[]'], 0, 'Gets a hero up a cliff.'),
            'rest(': ('rest', [], 0, ''),
            'zap(z, ': ('zap', ['God who', 'GOLD volts'], 1, 'Zaps someone.'),
            'SORT(': ('SORT', ['GOLD numbers[]'], 0, 'Puts an array in order, from small to big.'),
            'LEAST(1,': ('LEAST', ['number a', 'number b'], 1, 'The smallest of two numbers.'),
            'ECHO(LEAST(1, 2)': ('ECHO', ['what to show'], 0, 'Leave it empty to show an empty line.'),
            'climb(h, c); (': None, 'nothing(': None, 'fake(': None, 'QUEST climb(': None,
            'ECHO(1)': None, '(1 + ': None,
        }
        program = 'SUMMON "gods"; SUMMON "basics";\n' + PROGRAM
        answers = self.ask(*(
            ['parameterHelp', program + typed, '\n|>|\n', FILES] for typed in cases))
        for (typed, expected), answer in zip(cases.items(), answers, strict=True):
            with self.subTest(typed):
                if answer:
                    self.assertTrue((program + typed)[answer['start']:].startswith(answer['name'] + '('))
                    answer = answer['name'], answer['parameters'], answer['active'], answer['detail']
                self.assertEqual(answer, expected)
