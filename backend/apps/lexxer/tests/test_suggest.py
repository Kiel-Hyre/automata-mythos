import json
import subprocess
import unittest
from pathlib import Path

from backend.apps.lexxer.generate.myth.check import BUILTINS
from backend.apps.lexxer.generate.myth.lex import reserved_words

from .runner import NODE

PROGRAM = '''\
?? Cerberus isn't a name
CHEST Hero |<| SONG name; GOLD cunning = max(1, cost), age; |>|
GOLD cost = 1, coins[2] = {1, copy};
PANDORA SONG CITY = "Corinth";
QUEST climb(Hero champion, GOLD cliff[]) |<| |>|
OLYMPUS |<|
  CHRONO (GOLD count PAST 1 FUTURE 3) |<| |>|
  '''


@unittest.skipUnless(NODE, 'Node.js is needed to try the suggestions')
class SuggestTests(unittest.TestCase):

    def ask(self, *questions):
        lines = ''.join(json.dumps(question) + '\n' for question in questions)
        answer = subprocess.run(
            [NODE, str(Path(__file__).with_name('suggest.mjs'))], input=lines,
            capture_output=True, encoding='utf-8', timeout=30, check=True)
        return [json.loads(line) for line in answer.stdout.splitlines()]

    def test_words_are_those_of_the_compiler(self):
        [words, builtins] = self.ask()[0]
        self.assertEqual(sorted(words), sorted([*reserved_words, 'BLESSED', 'CURSED']))
        self.assertEqual(sorted(builtins), sorted(BUILTINS))

    def test_suggestions(self):
        cases = {
            'A': ['AND'],
            'a': ['AND'],
            'C': ['CHEST', 'CHOP', 'CHRONO', 'CITY', 'CURSED',
                'champion', 'cliff', 'climb', 'coins', 'cost', 'count'],
            'co': ['coins', 'cost', 'count'],
            'x = to': ['toGold', 'toSilver', 'toSong'],
            'IN': [],  # there is nothing left to add
            'ECHO(h': ['HEAD', 'HERMES', 'HYDRA', 'Hero'],
            'ECHO("a?? \\"" + l': ['length'],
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
        }
        answers = self.ask(*([PROGRAM + typed, '\n|>|\n'] for typed in cases))[1:]
        for (typed, expected), answer in zip(cases.items(), answers, strict=True):
            with self.subTest(typed):
                self.assertEqual(answer, expected)

    def test_the_word_itself_is_not_a_suggestion(self):
        self.assertEqual(
            self.ask(['OLYMPUS |<| co', 'unt; |>|'], ['GOLD count; co', 'unt; |>|'])[1:],
            [[], ['count']])
