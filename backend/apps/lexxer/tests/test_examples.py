"""
The programs in examples/ are the first ones people see, so they have to work.
"""
from pathlib import Path

from backend.apps.lexxer.generate.myth.compiler import check_source
from backend.apps.lexxer.generate.myth.lex import MythLexer, reserved_words
from backend.apps.lexxer.generate.myth.library import QUESTS

from .runner import RunTestCase

EXAMPLES = Path(__file__).resolve().parents[4] / 'examples'

EXPECTED = {
    'hello': ([], ['Hello from Olympus!']),
    'fizzbuzz': ([], ['1', '2', 'Fizz', '4', 'Buzz', 'Fizz', '7', '8', 'Fizz', 'Buzz',
        '11', 'Fizz', '13', '14', 'FizzBuzz']),
    'guess': (['Vince', '3', '9', '7'], ['What is your name, hero?',
        'Guess a number from 1 to 10', 'Higher!', 'Guess a number from 1 to 10', 'Lower!',
        'Guess a number from 1 to 10', 'Vince found it in 3 tries']),
    'quests': ([], ['10! = 3628800', 'Average: 87.5', '*', '**', '***', '****']),
    'heroes': ([], [
        'Atalanta hits Achilles with a bow, 70 hp left',
        'Achilles hits Atalanta with a spear, 55 hp left',
        'Atalanta hits Achilles with a bow, 40 hp left',
        'Achilles hits Atalanta with a spear, 10 hp left',
        'Atalanta hits Achilles with a bow, 10 hp left',
        'Achilles hits Atalanta with a spear, 0 hp left',
        'Achilles wins!']),
    'sorting': ([], ['Before: 42 7 19 3 88 1 ', 'After:  1 3 7 19 42 88 ']),
    'voyage': ([], ['Argo is 480 miles from home', 'Argo is 1680 miles from home',
        'Argo is 1960 miles from home', 'The longest leg took 30 of 49 days']),
    'calculator': ([], ['2 + 3 = 5', '2 * 3 = 6', '1 + 2 + 3 + 4 = 10',
        '1 * 2 * 3 * 4 = 24', '20 + 22 = 42']),
    'linked_list': ([], ['1. Troy', '2. Ogygia', '3. Ithaca']),
}


class ExampleTests(RunTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.files = {
            path.stem: path.read_text(encoding='utf-8') for path in EXAMPLES.glob('*.myth')}

    def test_every_example(self):
        files = self.files
        for name, source in files.items():
            with self.subTest(name):
                result = check_source(source, name, files)
                self.assertEqual((result.errors, result.warnings), ([], []))
        self.assertEqual(
            {name for name, source in files.items() if 'OLYMPUS |<|' in source},
            {*EXPECTED, 'odyssey'})
        for name, (inputs, lines) in EXPECTED.items():
            with self.subTest(name):
                self.assertPrints(files[name], *lines, inputs=inputs, files=files)

    def test_odyssey(self):
        """The one that shows everything, so it has to use everything."""
        text = ''.join(self.files[name] for name in ('odyssey', 'crew', 'monsters'))
        lexer = MythLexer()
        lexer.input(text)
        used = {token.value for token in lexer.TOKEN_LIST}
        for word in [*reserved_words, 'BLESSED', 'CURSED', *QUESTS]:
            self.assertIn(word, used)
        kinds = {token.type for token in lexer.TOKEN_LIST}
        self.assertEqual(set(MythLexer.tokens) - kinds, set())

        def play(*inputs):
            answer = self.run_program(
                self.files['odyssey'], *inputs, files=self.files)
            self.assertIsNone(answer['error'])
            return answer['output']

        lines = play('Circe', 'BSBS', '3', '2')
        self.assertIn('What an honor, Circe!', lines)
        self.assertIn('Last on board: Elpenor', lines)
        self.assertIn('That is not one of them', lines)
        left, home = lines.index('Who left:'), lines.index('Who came home:')
        self.assertTrue(all('\t100 hp' in line for line in lines[left + 1:home]))
        self.assertFalse(all('\t100 hp' in line for line in lines[home + 1:home + 4]))
        self.assertIn('Points are GOLD, an average is SILVER', lines)
        self.assertIn('Rich: BLESSED, captain: Circe, letters: 5', lines)
        self.assertEqual(play('', '?', '1')[-1], 'Try other weapons')
