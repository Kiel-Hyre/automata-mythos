import { describe, equal, EXAMPLES, format, noMatch, test } from './tools.mjs';

const MESSY = `\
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
?? the end`;
const TIDY = `\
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
`;

describe('Format', () => {
  const tidy = source => {
    const { text, errors } = format(source);
    equal(errors, []);
    return text;
  };

  // The tokens and the comments, without the space around them
  const PIECE = /\?\*[^]*?\*\?|\?\?.*|"(?:[^"\\\n]|\\.)*"|\|[<>]\||[\w.]+|[-+*/%^<>=!]=|[^\s]/g;
  const isComment = piece => /^\?[?*]/.test(piece);
  const parts = source => {
    const pieces = source.match(PIECE);
    return [
      pieces.filter(piece => !isComment(piece)),
      pieces.filter(isComment).map(piece => piece.slice(2).trim().replace(/\n\s*/g, '\n'))
    ];
  };

  test('a messy program', () => {
    equal(tidy(MESSY), TIDY);
    equal(tidy(TIDY), TIDY);
  });

  test('held quests', () => {
    equal(tidy('SUMMON "a"AS  b;QUEST f( QUEST < GOLD [ ] > g ( GOLD n ) ,GOLD a)' +
      'REWARD QUEST<QUEST <GOLD>( ) >( GOLD n)|<|TRIAL(a<2 AND 3>(a))|<||>||>|OLYMPUS|<|b . f ( );QUEST f=b.g;|>|'), `\
SUMMON "a" AS b;
QUEST f(QUEST<GOLD[]> g(GOLD n), GOLD a) REWARD QUEST<QUEST<GOLD>()>(GOLD n) |<|
  TRIAL (a < 2 AND 3 > (a)) |<| |>|
|>|

OLYMPUS |<|
  b.f();
  QUEST f = b.g;
|>|
`);
  });

  test('block comments', () => {
    for (const [source, expected] of Object.entries({
      '?* My\n   program *?\nOLYMPUS|<|ECHO( ?*x*? 1?* y *?+2 ?* z *? );?* end *?\n|>|':
        '?* My\n   program *?\nOLYMPUS |<|\n  ECHO(?*x*? 1 ?* y *? + 2 ?* z *?);  ?* end *?\n|>|\n',
      'OLYMPUS |<|\n      ?* two\n         lines\n      *? ECHO(3); |>|':
        'OLYMPUS |<|\n  ?* two\n     lines\n  *?\n  ECHO(3);\n|>|\n',
      'QUEST f() |<| |>|\n?* about g\n?? too *?\nQUEST g() |<| |>|':
        'QUEST f() |<| |>|\n\n?* about g\n?? too *?\nQUEST g() |<| |>|\n',
      'GOLD a ?*\n b *? = 1;': 'GOLD a\n  ?*\nb *?\n  = 1;\n'
    })) {
      equal(tidy(source), expected);
      equal(tidy(expected), expected);
    }
  });

  test('generics', () => {
    equal(tidy('QUEST  f < T,U >( T a,U b[] )|<|TRIAL(a<b AND b>(a))|<||>||>|OLYMPUS|<||>|'), 'QUEST f<T, U>(T a, U b[]) |<|\n  TRIAL (a < b AND b > (a)) |<| |>|\n|>|\n\nOLYMPUS |<| |>|\n');
  });

  test('examples are tidy', () => {
    for (const source of Object.values(EXAMPLES)) equal(tidy(source), source);
  });

  // Scramble the space between tokens, and look at what comes back.
  test('nothing is lost from any layout', () => {
    let seed = 1;
    const random = size => {
      seed = (seed * 48271) % 2147483647; // the same ones every time
      return seed % size;
    };
    const gaps = [' ', ' ', ' ', '\n', '\n\n\n', '\t', ' ?? note\n', '\n?? note\n', ' ?* a\n  b *? '];
    for (const source of [TIDY, ...Object.values(EXAMPLES)]) {
      const [tokens] = parts(source);
      for (let i = 0; i < 40; i++) {
        const scrambled = tokens.map(token => token + gaps[random(gaps.length)]).join('');
        const formatted = tidy(scrambled);
        equal(parts(formatted), parts(scrambled));
        equal(tidy(formatted), formatted);
        noMatch(formatted, /\n\n\n|[ \t]\n|\t/);
      }
    }
  });

  test('errors', () => {
    const { text, errors } = format('OLYMPUS |<|');
    equal(text, null);
    equal(errors.length, 1);
  });
});
