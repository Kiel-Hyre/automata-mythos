import { compile, describe, equal, fails, has, hasNot, ok, olympus, play, prints, test } from './tools.mjs';

describe('Optimize', () => {
  // OLYMPUS becomes only these instructions.
  const becomes = (body, expected = [], { before = '', detail = null } = {}) => {
    const result = compile(before + olympus(body));
    equal(result.errors, []);
    const main = result.wat.split('\n  (func $main')[1].split('\n  )')[0].split('\n').slice(1);
    equal(main.filter(line => !line.includes('(local')).map(line => line.trim()), [...expected]);
    if (detail) {
      equal(result.steps[4 - (before.includes('SUMMON') ? 0 : 1)].detail, detail);
    }
  };

  // The program does the same as without the optimizer.
  const same = (source, inputs = []) => {
    const better = play(source, [...inputs]);
    equal(better, play(source, inputs, { way: 'plain' }));
    return better;
  };

  test('a held quest stays', () => {
    const source = 'QUEST a() |<| ECHO("a"); |>| QUEST b() |<| ECHO("b"); |>| QUEST unused() |<| ECHO("c"); |>|' +
      'CHEST Box |<| QUEST go = a; |>|' + olympus('Box box; box.go(); QUEST f = b; f();');
    equal(same(source).output, ['a', 'b']);
    const wat = compile(source).wat;
    has(wat, '(table 3 funcref)');
    hasNot(wat, '$unused');
    hasNot(compile(olympus('ECHO(1);')).wat, 'funcref');
  });

  test('values that are known', () => {
    for (const [value, known] of [
      ['2 * 3', 6], ['(1 + 2) * -4', -12], ['-7 / 2', -3], ['-7 % 3', -1], ['7 % -3', 1],
      ['2 ^ 62', 2n ** 62n], ['(-1) ^ 999999999999', -1], ['MEASURE("ñ🔥")', 2],
      ['GOLD(-2.9)', -2], ['GOLD(2.0 * 4)', 8], ['X * X', 25], ['LOCAL + 1', 8],
      ['-9223372036854775807 - 1', -(2n ** 63n)]
    ]) {
      becomes(`PANDORA GOLD LOCAL = X + 2; GOLD a = ${value};`,
        [`i64.const ${known}`, 'local.set $a_0'],
        { before: 'SUMMON "basics"; PANDORA GOLD X = 5;' });
    }
    for (const [value, known] of [
      ['1 < 2', 1], ['"a" > "B" AND NOT CURSED', 1], ['"é" < "z"', 0], ['1.5 >= 2', 0],
      ['CURSED AND 1 / 0 == 1', 0], ['BLESSED OR 1 / 0 == 1', 1], ['"" != ""', 0]
    ]) {
      becomes(`FATE a = ${value};`, [`i32.const ${known}`, 'local.set $a_0']);
    }
    becomes('ECHO("Hi " + NAME + 1 + BLESSED);', ['i32.const 1120', 'call $echo'],
      { before: 'PANDORA SONG NAME = "Io";', detail: '6 values worked out' });
  });

  test('what goes wrong still does', () => {
    for (const value of ['1 / 0', '1 % 0', '9223372036854775807 + 1', '-(-9223372036854775807 - 1)',
        '2 ^ 64', '3 ^ 41', '2 ^ -1', '10 ^ 99999999', '1.0 / 0', '1.5 % 0',
        '(-9223372036854775807 - 1) / -1', 'GOLD(9.9 * 10.0 ^ 30)', 'GOLD("x")']) {
      const answer = same(olympus(`ECHO("a");\nECHO(${value});`));
      equal([answer.output, answer.line], [['a'], 3]);
    }
    fails(olympus('CHRONO (GOLD i PAST 1 FUTURE 2 DAY 1 - 1) |<| ECHO(i); |>|'),
      'DAY is too small', 2);
  });

  test('numbers are the same', () => {
    const numbers = ['0', '1', '-1', '7', '-7', '64', '9223372036854775807', '0.5', '-2.25', '-3.0',
      '9007199254740993', '1234567890123456.75'];
    const works = [];
    const stops = [];
    for (const a of numbers) {
      for (const b of numbers) {
        for (const op of ['+', '-', '*', '/', '%', '==', '<', '>=']) {
          const line = `ECHO((${a}) ${op} (${b}));`;
          (play(olympus(line)).error === null ? works : stops).push(line);
        }
      }
    }
    const answer = same(olympus(works.join('\n')));
    equal(answer.output.length, works.length);
    // Too big for GOLD, or divided by zero
    ok(stops.length > 40 && stops.length < 60, stops.length);
    for (const line of stops) ok(same(olympus(line)).error !== null, line);
  });

  test('code that never runs', () => {
    becomes('TRIAL (CURSED) |<| ECHO("a"); |>| VERDICT |<| GOLD a = 1; |>|',
      ['i64.const 1', 'local.set $a_0'], { detail: '1 statement that can never run left out' });
    becomes('PROPHECY (1 > 2) |<| ECHO("a"); |>|');
    const source = `
            QUEST f(GOLD x) REWARD GOLD |<|
              TRIAL (x > 5) |<| BESTOW 1; |>|
              RETRIAL (BLESSED) |<| BESTOW 2; |>|
              VERDICT |<| ECHO("a"); BESTOW 3; |>|
            |>|
            QUEST g() REWARD GOLD |<|
              TRIAL (BLESSED) |<| BESTOW 4; |>|
              ECHO("b");
              BESTOW 5;
            |>|
            QUEST h() |<| h(); |>|
            ` + olympus(`
            ECHO(f(6) + f(5) + g());
            PROPHECY (BLESSED) |<| TRIAL (NOT CURSED) |<| STOP; |>| ECHO("c"); |>|
            `);
    equal(same(source).output, ['7']);
    equal(compile(source).steps[3].detail, '1 value worked out, 5 statements that can never run left out, 1 unused QUEST left out');
  });

  test('only what is used', () => {
    let result = compile(olympus('ECHO("a");'));
    ok(result.wasm.length < 500);
    hasNot(result.wat, '$pow');
    result = compile(olympus('ECHO(ROUND(ROOT(16)));', 'basics'));
    equal(result.wat.split('(func $quest_').length - 1, 2);
    prints(`
            CHEST Box |<| GOLD size = first(); |>|
            QUEST first() REWARD GOLD |<| BESTOW second() + 1; |>|
            QUEST second() REWARD GOLD |<| BESTOW LATE; |>|
            GOLD early = second();
            PANDORA GOLD LATE = 5;
            ` + olympus('Box box; ECHO(box.size + " " + early);'), ['6 5']);
  });
});
