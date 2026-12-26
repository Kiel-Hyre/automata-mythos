"""
The programs in examples/ are the first ones people see, so they have to work.
"""
from pathlib import Path

from backend.apps.lexxer.generate.myth.compiler import check_source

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
    'linked_list': ([], ['1. Troy', '2. Ogygia', '3. Ithaca']),
}


class ExampleTests(RunTestCase):

    def test_every_example(self):
        self.assertEqual({path.stem for path in EXAMPLES.glob('*.myth')}, set(EXPECTED))
        for name, (inputs, lines) in EXPECTED.items():
            with self.subTest(name):
                source = (EXAMPLES / f'{name}.myth').read_text(encoding='utf-8')
                self.assertPrints(source, *lines, inputs=inputs)
                self.assertEqual(check_source(source)[1].warnings, [])
