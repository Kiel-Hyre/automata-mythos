import { check, compile, describe, equal, fails, format, has, hasNot, LIBRARY, match, ok, olympus, play, prints, test, zip } from './tools.mjs';

const HEROES = `\
SUMMON "weapons";
PANDORA GOLD START = MIGHT * 10;
CHEST Hero |<|
  GOLD hp = START;
  Weapon weapon;
|>|
QUEST hurt(Hero hero, GOLD times) |<|
  hero.hp = hero.hp / times;
|>|
`;
const WEAPONS = `\
PANDORA GOLD MIGHT = 5;
CHEST Weapon |<| SONG name = "bow" + 1 / (MIGHT - 5 + zero()); |>|
QUEST zero() REWARD GOLD |<| BESTOW 1; |>|
OLYMPUS |<| ECHO("only when this is the main file"); |>|
`;
const FILES = { heroes: HEROES, weapons: WEAPONS, other: 'GOLD unrelated = 1 / 0;' };

describe('Summon', () => {
  // Each error is [file, line, part of the message].
  const wrong = (source, expected = [], { files = FILES } = {}) => {
    const errors = compile(source, 'main', files).errors;
    equal(errors.map(e => [e.file, e.line]), expected.map(e => e.slice(0, 2)), errors);
    for (const [error, [, , message]] of zip(errors, expected)) {
      has(error.message, message);
    }
  };

  test('everything from another file', () => {
    prints(olympus(`
            Hero hero;
            hurt(hero, 2);
            ECHO(hero.hp + " " + hero.weapon.name + " " + START);
            `, 'heroes'), ['25 bow1 50'], { files: FILES });
    prints(olympus('ECHO(MIGHT);', 'weapons.myth'), ['5'], { files: FILES });
  });

  test('steps', () => {
    const result = compile(olympus('ECHO(START);', 'heroes'), 'quest', FILES);
    equal(result.steps.map(step => [step.name, step.success]), [
      ['Lexer', true], ['Summoner', true], ['Parser', true], ['Checker', true],
      ['Optimizer', true], ['Code generator', true]]);
    equal(result.steps[1].detail, 'brought in weapons.myth, heroes.myth');
    equal(result.files, ['quest', 'weapons', 'heroes']);
  });

  test('errors while running name the file', () => {
    fails(olympus('Hero hero;\nhurt(hero, 0);', 'heroes'),
      "Can't divide by zero", 8, { files: FILES, file: 2 });
    fails(olympus('Hero hero;\nhurt(NONE, 1);', 'heroes'),
      'This CHEST is NONE', 8, { files: FILES, file: 2 });
    fails(olympus('Hero hero;\nECHO(1 / hero.hp / 0);', 'heroes'),
      "Can't divide by zero", 3, { files: FILES });
    const broken = { ...FILES, weapons: WEAPONS.replaceAll('BESTOW 1', 'BESTOW 0') };
    fails(olympus('Hero hero;', 'heroes'),
      "Can't divide by zero", 2, { files: broken, file: 1 });
  });

  test('files that cannot be used', () => {
    wrong(olympus('', 'heros'),
      [['main', 1, "no file named 'heros.myth'. Did you mean 'heroes'?"]]);
    wrong(olympus('', 'main'), [['main', 1, "can't SUMMON itself"]]);
    wrong(olympus('', 'a'), [['b', 2, 'a.myth and b.myth need each other']],
      { files: { a: 'SUMMON "b";', b: '\nSUMMON "a";' } });
    wrong(olympus('', 'a'), [['a', 2, 'Character not found'], ['b', 1, 'quotation']],
      { files: { a: 'SUMMON "b";\n@', b: 'SONG s = "' } });
    wrong(olympus('GOLD x', 'a'), [['a', 1, "Missing ';'"], ['main', 2, "Missing ';'"]],
      { files: { a: 'GOLD b' } });
    wrong(olympus('x = 1;', 'a'), [['a', 1, 'needs GOLD but got SONG'],
      ['main', 2, "'x' is not declared"]], { files: { a: 'GOLD b = "";' } });
    wrong('OLYMPUS |<| SUMMON "a"; |>|', [['main', 1, 'must be written before OLYMPUS']]);
    wrong('SUMMON heroes;' + olympus(''), [['main', 1, 'like SUMMON "basics";']]);
    wrong('SUMMON "heroes";', [['main', 1, 'needs an OLYMPUS']]);
  });

  test('only what a file summons itself', () => {
    wrong(olympus('ECHO(MIGHT);\nWeapon w;\nECHO(zero());', 'heroes'),
      [['main', 2, 'MIGHT\' is in weapons.myth. Write SUMMON "weapons"; at the top'],
      ['main', 3, "'Weapon' is in weapons.myth"], ['main', 4, "'zero' is in weapons.myth"]]);
    wrong('SUMMON "a"; GOLD secret;\n' + olympus('ECHO(peek());'),
      [['a', 1, "'secret' is in main.myth, which needs this file itself"]],
      { files: { a: 'QUEST peek() REWARD GOLD |<| BESTOW secret; |>|' } });
  });

  test('every file has its own names', () => {
    const files = {
      lions: `
                CHEST Beast |<| SONG name = "lion"; GOLD cubs[2]; |>|
                GOLD total = 1;
                QUEST show(Beast b) |<| total += 1; ECHO(b.name + " " + total); |>|
                QUEST lion() REWARD Beast |<| Beast all[2]; BESTOW all[1]; |>|
                QUEST roar() |<| show(lion()); |>|
                `,
      snakes: `
                CHEST Beast |<| GOLD length = 3; SONG kind = "snake"; |>|
                GOLD total = 100;
                QUEST show(Beast b, GOLD times) |<| total += times; ECHO(b.kind + " " + b.length + " " + total); |>|
                QUEST hiss() |<| Beast nest[1]; Beast many[1][1]; show(nest[0], 5); show(GEMINI(many[0][0]), 5); |>|
                `};
    prints('SUMMON "lions"; SUMMON "snakes";' + olympus('roar(); hiss(); roar(); ECHO(lion().name);'),
      ['lion 2', 'snake 3 105', 'snake 3 110', 'lion 3', 'lion'], { files });
    // Its own name goes before the one from another file
    prints(`
            SUMMON "lions"; GOLD total = 7; QUEST show(GOLD n) |<| ECHO(n + total); |>|
            ` + olympus('show(1); roar(); ECHO(total);'), ['8', 'lion 2', '7'], { files });
    prints('SUMMON "basics"; QUEST LEAST(GOLD a) REWARD GOLD |<| BESTOW a * 2; |>|'
      + olympus('ECHO(LEAST(4)); ECHO(GREATEST(1, 2));'), ['8', '2']);
  });

  test('a name that could mean two things', () => {
    const files = {
      a: 'CHEST Hero |<| GOLD hp; |>| GOLD total; QUEST hit(Hero h) |<| h.hp -= total; |>| QUEST one() |<| |>|',
      b: 'CHEST Hero |<| GOLD hp; |>| GOLD total; QUEST hit() |<| |>| GOLD one;' +
        'QUEST make() REWARD Hero |<| Hero h; BESTOW h; |>| QUEST LEAST() |<| |>|',
      c: 'SUMMON "a"; QUEST start() |<| Hero h; hit(h); |>|'};
    const both = "is in a.myth and in b.myth, so it could mean both. Give one of the files a short name, " +
      'like SUMMON "a" AS a; and write a.';
    const two = 'SUMMON "a"; SUMMON "b";';
    wrong(two + olympus('make();'), [], { files });
    wrong(two + olympus('hit();\nECHO(total);\nHero h; h.hp = "";\none();'),
      [['main', 2, "'hit' " + both + 'hit'], ['main', 3, "'total' " + both + 'total'],
      ['main', 4, "'Hero' " + both + 'Hero'], ['main', 5, "'one' " + both + 'one']], { files });
    // What that message says to do has to work
    wrong('SUMMON "a" AS a; SUMMON "b";' + olympus('hit(); a.hit(NONE); a.one(); Hero h; h.hp = a.total;'), [],
      { files });
    wrong('SUMMON "c"; SUMMON "b";' + olympus('start(); hit();'), [], { files });
    wrong('SUMMON "basics"; SUMMON "b";' + olympus('ECHO(LEAST(1, 2));'),
      [['main', 2, "'LEAST' is in b.myth and in basics.myth"]], { files });
    wrong('SUMMON "a";\nSUMMON "b";\nQUEST hit() |<| Hero h; |>|' + olympus('hit();'),
      [['main', 3, "'Hero' " + both]], { files });
    // Two types with one name are still two types
    wrong('SUMMON "b"; CHEST Hero |<| |>|\nQUEST go(Hero hero) |<| |>|' + olympus('go(make());'),
      [['main', 3, "'hero' of go needs Hero (main.myth) but got Hero (b.myth)"]], { files });
  });

  test('a short name', () => {
    prints(olympus(`
            h.Hero hero;
            h.Hero both[] = {hero, hero};
            h.hurt(both[1], 2);
            ECHO(hero.hp + " " + w.MIGHT + h.START);
            QUEST hurt = h.hurt;
            hurt(hero, 5);
            ECHO(hero.hp);`).replaceAll('OLYMPUS', 'SUMMON "heroes" AS h; SUMMON "weapons.myth" AS w; OLYMPUS'),
      ['25 550', '5'], { files: FILES });
    prints(`SUMMON "basics" AS b; SUMMON "heroes" AS h;
            QUEST best(h.Hero a, GOLD list[]) REWARD h.Hero |<| a.hp = b.GREATEST(b.TOTAL(list), 1); BESTOW a; |>|
            h.Hero first; CHEST Team |<| h.Hero one; QUEST<h.Hero> choose = best; |>|` + olympus(`
            GOLD list[] = {3, 1, 2}; b.SORT(list); Team t; ECHO(t.choose(first, list).hp + b.MEASURE("abc") + list[0]);
            HERMES (h.Hero hero IN {first}[0]) |<| |>|`).replaceAll('HERMES (h.Hero hero IN {first}[0]) |<| |>|', ''), ['10'], { files: FILES });
  });

  test('generics from another file', () => {
    const files = { box: 'GOLD opened; QUEST open<T>(T x) REWARD T |<| opened += 1;\nECHO(opened + kind(x)); BESTOW x; |>|' +
      'QUEST kind<T>(T x) REWARD SONG |<| BESTOW ORACLE(x); |>|', heroes: 'CHEST Hero |<| GOLD hp = 5; |>|' };
    prints('SUMMON "box" AS b; SUMMON "heroes";' + olympus(
      'Hero h; ECHO(b.open(h).hp + b.open(7)); b.open("");'), ['1Hero', '2GOLD', '12', '3SONG'], { files });
    wrong('SUMMON "box";' + olympus('GOLD a[2];\nopen(a);\nkind(1);'), [], { files });
    const broken = { box: files.box.replaceAll('opened + kind(x)', 'x') };
    wrong('SUMMON "box";' + olympus('open(1);\nGOLD a[2];\nopen(a);'),
      [['box', 2, "ECHO can't show an array (GOLD[]). Show its parts one by one (T is GOLD[] here, " +
        'because of line 4 in main.myth)']], { files: broken });
  });

  test('mistakes with a short name', () => {
    const short = 'SUMMON "heroes" AS h;';
    for (const [body, ...expected] of [
      ['hurt(NONE, 1);\nHero x;\nECHO(START);', ['main', 2, "'hurt' is in heroes.myth, so write h.hurt"],
        ['main', 3, 'so write h.Hero'], ['main', 4, 'so write h.START']],
      ['h.hurtt(NONE, 1);\nh.Heroo x;', ['main', 2, "There is no 'hurtt' in heroes.myth. Did you mean 'hurt'?"],
        ['main', 3, "There is no 'Heroo' in heroes.myth. Did you mean 'Hero'?"]],
      ['ECHO(h.MIGHT);', ['main', 2, "There is no 'MIGHT' in heroes.myth"]],
      ['GOLD h;', ['main', 2, "'h' already stands for heroes.myth"]],
      ['ECHO(h);', ['main', 2, "'h' stands for the file heroes.myth"]],
      ['GOLD h.x = 1;', ['main', 2, "can't have a dot in it"]],
      ['h.START = 1;', ['main', 2, "'h.START' is a PANDORA"]]
    ]) {
      wrong(short + olympus(body), [...expected]);
    }
    wrong(short + '\nSUMMON "weapons" AS h;' + olympus(''),
      [['main', 2, "'h' already stands for heroes.myth"]]);
    wrong(short + '\nQUEST h() |<| |>|' + olympus(''),
      [['main', 2, "'h' already stands for heroes.myth"]]);
    // One file can be there in both ways, and a field can have any name
    wrong(short + 'SUMMON "heroes"; CHEST P |<| Hero h; |>|' + olympus('P p; p.h.hp = h.START + START;'));
  });

  test('names that are taken', () => {
    wrong('GOLD hero;\nQUEST hero() |<| |>|\nCHEST hero |<| |>|' + olympus(''),
      [['main', 2, "'hero' is already declared on line 1"], ['main', 3, "'hero' is already declared on line 1"]]);
    wrong(olympus('Hero(1);', 'heroes'), [['main', 2, "'Hero' is not a QUEST"]]);
  });

  test('warnings', () => {
    const warnings = (source, name = 'main') => {
      return check(source, name, FILES).warnings.map(w => [w.file, w.line, w.message]);
    };
    equal(warnings(HEROES, 'heroes'), []);
    equal(warnings('QUEST f(GOLD a) |<| |>|'), [['main', 1, "'a' is never used"]]);
    equal(warnings(olympus('GOLD START = 1; ECHO(START);', 'heroes')), [
      ['main', 1, 'Nothing from heroes.myth is used'],
      ['main', 2, "'START' hides the one in heroes.myth. Give one of them another name"]]);
    equal(warnings(olympus('GOLD MIGHT = START; ECHO(MIGHT);', 'heroes')), []);
    equal(warnings(`SUMMON "heroes"; SUMMON "basics"; QUEST hurt() |<| ECHO(START); |>|
            QUEST zero() |<| |>| QUEST SORT() |<| zero(); ECHO(LEAST(1, 2)); |>|` + olympus('hurt(); SORT();')), [
      ['main', 1, "'hurt' hides the one in heroes.myth. Give one of them another name"],
      ['main', 2, "'SORT' hides the one in basics.myth. Give one of them another name"]]);
    equal(warnings('SUMMON "heroes"; SUMMON "heroes";' + olympus('ECHO(START);')), [['main', 1, 'heroes.myth is already summoned']]);
    equal(warnings('SUMMON "heroes" AS h;' + olympus('GOLD START = 1; ECHO(START);')), [['main', 1, 'Nothing from heroes.myth is used']]);
    equal(warnings('SUMMON "heroes" AS h;' + olympus('ECHO(h.START);')), []);
  });
});

describe('Basics', () => {
  const shows = (pairs, before = '') => {
    prints(
      olympus(before + pairs.map(([value, ]) => `ECHO(${value});\n`).join(''), 'basics'),
      [...pairs.map(([, shown]) => shown)]);
  };

  test('the library is tidy', () => {
    for (const [name, source] of Object.entries(LIBRARY)) {
      equal(format(source), { text: source, errors: [] });
      const result = check(source, name);
      equal([result.errors, result.warnings], [[], []]);
    }
  });

  test('numbers', () => {
    shows([
      ['LEAST(2, 1)', '1'], ['LEAST(1, 2)', '1'], ['LEAST(-1, 0.5)', '-1.0'],
      ['GREATEST(2, 1)', '2'], ['GREATEST(LEAST(5, 9), LEAST(7, 6))', '6'],
      ['GREATEST(1.5, 2)', '2.0'], ['ABSOLUTE(-5)', '5'], ['ABSOLUTE(5)', '5'],
      ['ABSOLUTE(-0.5)', '0.5'], ['ROUND(2.5)', '3'], ['ROUND(-2.5)', '-3'],
      ['ROUND(2.4)', '2'], ['ROUND(7)', '7'], ['ROOT(2)', '1.41421']
    ]);
    fails(olympus('ECHO(ABSOLUTE(-9223372036854775807 - 1));', 'basics'),
      'too big for GOLD', 2);
    fails(olympus('ECHO(ROOT(-1));', 'basics'), 'has no answer', 2);
  });

  test('songs and arrays', () => {
    shows([
      ['MEASURE("héllo ñ 🔥")', '9'], ['MEASURE("")', '0'], ['MEASURE(numbers)', '5'],
      ['TOTAL(numbers)', '13'], ['FIND(numbers, 3)', '0'], ['FIND(numbers, 4)', '-1'],
      ['REPEAT("ab", 3) + REPEAT("x", 0)', 'ababab']
    ], 'GOLD numbers[] = {3, -1, 9, 0, 2}; GOLD none[0]; SORT(none);\n');
    prints(olympus(`
            GOLD numbers[] = {3, -1, 9, 0, 2, 9}; SONG line;
            SORT(numbers);
            HERMES (GOLD n IN numbers) |<| line += n + " "; |>|
            ECHO(line);
            `, 'basics'), ['-1 0 2 3 9 9 ']);
  });

  test('wrong values', () => {
    for (const [call, message] of [
      ['MEASURE(5)', 'MEASURE takes a SONG or an array, not GOLD'],
      ['MEASURE()', 'MEASURE takes 1 value but got 0'],
      ['LEAST(1, "a")', 'LEAST takes GOLD or SILVER, not SONG'],
      ['LEAST(1)', 'LEAST takes 2 values but got 1'],
      ['measure("a")', "no QUEST named 'measure'. Did you mean 'MEASURE'?"]
    ]) {
      const [error] = compile(olympus(`ECHO(${call});`, 'basics')).errors;
      has(error.message, message);
    }
    for (const name of ['MEASURE', 'LEAST', 'GREATEST', 'ABSOLUTE', 'SORT']) {
      const [error] = compile(olympus(`${name}(1);`)).errors;
      equal(error.message, `${name} is in basics.myth. Write SUMMON "basics"; at the top to use it`);
    }
  });

  test('names in files that are not summoned', () => {
    const files = { party:
      '?? QUEST fake()\nCHEST Hero |<| GOLD hp; |>|\nQUEST hit(GOLD a) |<| ECHO(a); |>|' };
    for (const [body, message] of Object.entries({
      'hit(1);': `'hit' is in party.myth. Write SUMMON "party"; at the top to use it`,
      'Hero h;': `'Hero' is in party.myth. Write SUMMON "party"; at the top to use it`,
      'fake();': "There is no QUEST named 'fake'",
      'hits(1);': "There is no QUEST named 'hits'"
    })) {
      const errors = check(olympus(body), 'main', files).errors;
      equal(errors.map(error => error.message), [message]);
    }
    equal(check(olympus('hit(1);', 'party'), 'main', files).errors, []);
  });
});
