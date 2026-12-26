import random
import unittest

from myth.compiler import format_source
from myth.lex import MythLexer

from .test_examples import EXAMPLES

MESSY = '''\
??no space
PANDORA   GOLD  X=1 ;GOLD a[2][2]={{1,2},{3,4}},b ;


CHEST P|<|;GOLD hp=- 5;;SONG n ;|>|QUEST f(GOLD a,GOLD b[ ])REWARD GOLD|<|

?? inside
BESTOW-a+-b[0]*( 2- -3 ) ;|>|
?? about main
OLYMPUS|<|


TRIAL(NOT(X==1)AND BLESSED)|<|ECHO( "a ?? b"+-1 );   ??trailing
;
|>|RETRIAL(X>=1)|<||>|


VERDICT|<|
?? only a comment
|>|
HYDRA(X)|<|
?? first
HEAD(1):ECHO(1);CHOP;

?? second
HEAD(2):SLAIN:ECHO();|>|
CHRONO(GOLD i PAST 1 FUTURE 3 DAY-1)|<|ECHO(i);|>|
P p;p . hp=GOLD( "1" );P q=GEMINI (p);
GOLD big[]={
1,?? one
2
};
ECHO("a"
+"b") ; |>|
?? the end'''

TIDY = '''\
?? no space
PANDORA GOLD X = 1;
GOLD a[2][2] = {{1, 2}, {3, 4}}, b;

CHEST P |<|
  ;
  GOLD hp = -5;;
  SONG n;
|>|

QUEST f(GOLD a, GOLD b[]) REWARD GOLD |<|
  ?? inside
  BESTOW -a + -b[0] * (2 - -3);
|>|

?? about main
OLYMPUS |<|
  TRIAL (NOT (X == 1) AND BLESSED) |<|
    ECHO("a ?? b" + -1);  ?? trailing
    ;
  |>| RETRIAL (X >= 1) |<| |>| VERDICT |<|
    ?? only a comment
  |>|
  HYDRA (X) |<|
    ?? first
    HEAD (1):
      ECHO(1);
      CHOP;

    ?? second
    HEAD (2):
    SLAIN:
      ECHO();
  |>|
  CHRONO (GOLD i PAST 1 FUTURE 3 DAY -1) |<|
    ECHO(i);
  |>|
  P p;
  p.hp = GOLD("1");
  P q = GEMINI(p);
  GOLD big[] = {
    1,  ?? one
    2
  };
  ECHO("a"
    + "b");
|>|
?? the end
'''


class FormatTests(unittest.TestCase):
    maxDiff = None

    def tidy(self, source):
        formatted, errors = format_source(source)
        self.assertEqual(errors, [])
        return formatted

    def parts(self, source):
        lexer = MythLexer()
        lexer.input(source)
        return [t.value for t in lexer.TOKEN_LIST], [
            t.value[2:].strip() for t in lexer.COMMENT_LIST]

    def test_a_messy_program(self):
        self.assertEqual(self.tidy(MESSY), TIDY)
        self.assertEqual(self.tidy(TIDY), TIDY)

    def test_held_quests(self):
        self.assertEqual(self.tidy('SUMMON "a"AS  b;QUEST f( QUEST < GOLD [ ] > g ( GOLD n ) ,GOLD a)'
            'REWARD QUEST<QUEST <GOLD>( ) >( GOLD n)|<|TRIAL(a<2 AND 3>(a))|<||>||>|OLYMPUS|<|b . f ( );QUEST f=b.g;|>|'),
            '''\
SUMMON "a" AS b;
QUEST f(QUEST<GOLD[]> g(GOLD n), GOLD a) REWARD QUEST<QUEST<GOLD>()>(GOLD n) |<|
  TRIAL (a < 2 AND 3 > (a)) |<| |>|
|>|

OLYMPUS |<|
  b.f();
  QUEST f = b.g;
|>|
''')

    def test_block_comments(self):
        for source, expected in {
            '?* My\n   program *?\nOLYMPUS|<|ECHO( ?*x*? 1?* y *?+2 ?* z *? );?* end *?\n|>|':
                '?* My\n   program *?\nOLYMPUS |<|\n  ECHO(?*x*? 1 ?* y *? + 2 ?* z *?);  ?* end *?\n|>|\n',
            'OLYMPUS |<|\n      ?* two\n         lines\n      *? ECHO(3); |>|':
                'OLYMPUS |<|\n  ?* two\n     lines\n  *?\n  ECHO(3);\n|>|\n',
            'QUEST f() |<| |>|\n?* about g\n?? too *?\nQUEST g() |<| |>|':
                'QUEST f() |<| |>|\n\n?* about g\n?? too *?\nQUEST g() |<| |>|\n',
            'GOLD a ?*\n b *? = 1;': 'GOLD a\n  ?*\nb *?\n  = 1;\n',
        }.items():
            with self.subTest(source):
                self.assertEqual(self.tidy(source), expected)
                self.assertEqual(self.tidy(expected), expected)

    def test_generics(self):
        self.assertEqual(self.tidy('QUEST  f < T,U >( T a,U b[] )|<|TRIAL(a<b AND b>(a))|<||>||>|OLYMPUS|<||>|'),
            'QUEST f<T, U>(T a, U b[]) |<|\n  TRIAL (a < b AND b > (a)) |<| |>|\n|>|\n\nOLYMPUS |<| |>|\n')

    def test_examples_are_tidy(self):
        for path in EXAMPLES.rglob('*.myth'):
            with self.subTest(path.stem):
                source = path.read_text(encoding='utf-8')
                self.assertEqual(self.tidy(source), source)

    def test_nothing_is_lost_from_any_layout(self):
        """Scramble the space between tokens, and look at what comes back."""
        shuffle = random.Random(1)
        gaps = [' ', ' ', ' ', '\n', '\n\n\n', '\t', ' ?? note\n', '\n?? note\n']
        for source in [TIDY, *(p.read_text(encoding='utf-8') for p in EXAMPLES.rglob('*.myth'))]:
            tokens, _ = self.parts(source)
            for _ in range(40):
                scrambled = ''.join(t + shuffle.choice(gaps) for t in tokens)
                formatted = self.tidy(scrambled)
                self.assertEqual(self.parts(formatted), self.parts(scrambled))
                self.assertEqual(self.tidy(formatted), formatted)
                self.assertNotRegex(formatted, r'\n\n\n|[ \t]\n|\t')

    def test_errors(self):
        formatted, errors = format_source('OLYMPUS |<|')
        self.assertIsNone(formatted)
        self.assertEqual(len(errors), 1)
