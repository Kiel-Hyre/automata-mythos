// The worst that a program can do to the libraries and to the compiler. All of
// it has to end in time and with a message that a person can read.
import { runMythos } from '../runner/mythos.mjs';
import { check, compile, describe, equal, format, has, LIBRARY, match, ok, olympus, range, test, throws } from './tools.mjs';

const MANY = 20_000;
const VALUES = {
  SONG: ['', 'a', ' ', '🔥é\0\n', '"', '\\', '\\u12', '"\\ud800"', '{"a": [1, {"b": null}]}', 'a.0.b', '[', '['.repeat(MANY), '{"a":'.repeat(MANY),
    'x'.repeat(MANY), '1e999', '-', '0001-01-01', '9999-12-31', '2026-02-30', '99999999999999999999-01-01', '../../x', '__proto__', '0'],
  GOLD: ['0', '1', '-1', '2', '9223372036854775807', '-9223372036854775807', '55296', '1114112', '4294967296', '2147483648', '100000'],
  SILVER: ['0', '1', '-1', '0.5', '9007199254740993', '-9223372036854775807', `0.${'0'.repeat(300)}1`, `1${'0'.repeat(300)}.0`, `-1${'0'.repeat(300)}.0`]
};
// What the runtime says itself, and what the libraries say with std.os.stop
const FINE = new RegExp(['ran out of memory', 'too big for (GOLD|SILVER)', 'There is no', "can't have a size", "can't be repeated", 'not JSON', 'more than 500 values',
  'has no answer', 'below 0 has no root', 'only works from -1 to 1', 'above 0 has a log', 'too big to be exact', 'not a date', 'too far away', 'waiting for each other', 'the old one is empty',
  "doesn't work here", 'is NONE, so'].join('|'));

/** A program that reads what it gives to a QUEST, or null when that can't be read. */
function calling(file, name, params, reward, item) {
  const kinds = [];
  const lines = params.map((param, i) => {
    const [, given, isArray] = /^(\w+) \w+(\[\])?$/.exec(param) || [];
    const type = given === 'T' ? item : given;
    kinds.push([type, Boolean(isArray)]);
    return isArray ? `GOLD n${i}; OFFER(n${i}); ${type} v${i}[n${i}]; CHRONO (GOLD i PAST 0 FUTURE n${i} - 1) |<| OFFER(v${i}[i]); |>|`
      : `${type} v${i}; OFFER(v${i});`;
  });
  if (kinds.some(([type]) => !(type in VALUES))) return null;
  const call = `${file}.${name}(${params.map((_, i) => `v${i}`).join(', ')})`;
  let show = `ECHO(${call});`;
  if (!reward) show = `${call};`;
  else if (reward.endsWith('[]')) show = `ECHO(MEASURE(${call}));`;
  else if (reward === 'Reader') show = `ECHO(${call}.at);`;
  return { kinds, source: `SUMMON "basics"; SUMMON "${file}";${olympus(`${lines.join('\n')}\n${show}`)}` };
}

describe('Every QUEST of the libraries', () => {
  for (const [file, text] of Object.entries(LIBRARY).filter(([name]) => name.startsWith('std.') && name !== 'std.os')) {
    test(file, () => {
      let count = 0;
      for (const [, name, generic, params, reward] of text.matchAll(/^QUEST (\w+)(<[^>]*>)?\((.*?)\)(?: REWARD (\S+))?(?:;| \|<\|)/gm)) {
        for (const item of generic ? ['GOLD', 'SONG'] : ['']) {
          const program = calling(file, name, params.split(', ').filter(Boolean), reward?.replace(/;$/, ''), item);
          if (!program) continue;
          const { errors, wasm } = compile(program.source, 'main', {}, 2 ** 26);
          equal(errors, [], program.source);
          const choices = program.kinds.map(([type, isArray]) => {
            const values = VALUES[type];
            return isArray ? [['0'], ['1', values[1]], [String(values.length), ...values]] : values.map(value => [value]);
          });
          const total = choices.reduce((product, choice) => product * choice.length, 1);
          for (let n = 0; n < total; n += Math.floor(total / 30) | 1) {
            const inputs = [];
            let rest = n;
            for (const choice of choices) {
              inputs.push(...choice[rest % choice.length]);
              rest = Math.floor(rest / choice.length);
            }
            try {
              runMythos(wasm, { echo() {}, offer: () => inputs.shift(), call: quest => { throw new Error(`${quest} doesn't work here`); } });
            } catch ({ message }) {
              match(message, FINE);
            }
            count++;
          }
        }
      }
      ok(count);
    });
  }
});

describe('Programs for a compiler to choke on', () => {
  const some = (n, make) => range(n).map(make).join(' ');
  const PROGRAMS = {
    parentheses: n => olympus(`ECHO(${'('.repeat(n)}1${')'.repeat(n)});`),
    minus: n => olympus(`GOLD y = 1; ECHO(${'-('.repeat(n)}y${')'.repeat(n)});`),
    not: n => olympus(`ECHO(${'NOT '.repeat(n)}BLESSED);`),
    plus: n => olympus(`GOLD y = 1; ECHO(y${' + y'.repeat(n)});`),
    power: n => olympus(`GOLD y = 1; ECHO(y${' ^ y'.repeat(n)});`),
    and: n => olympus(`FATE y = BLESSED; ECHO(y${' AND y'.repeat(n)});`),
    joining: n => olympus(`ECHO(${'"0123456789" + '.repeat(n)}"");`),
    blocks: n => olympus(`${'TRIAL (BLESSED) |<| '.repeat(n)}ECHO(1);${' |>|'.repeat(n)}`),
    loops: n => olympus(`${'PROPHECY (CURSED) |<| '.repeat(n)}ECHO(1);${' |>|'.repeat(n)}`),
    retrials: n => olympus(`GOLD x = 1; TRIAL (x == 0) |<| |>| ${'RETRIAL (x == 2) |<| |>| '.repeat(n)}`),
    heads: n => olympus(`GOLD x = 1; HYDRA (x) |<| ${some(n, i => `HEAD ${i}: CHOP;`)} |>|`),
    calls: n => `QUEST f(GOLD n) REWARD GOLD |<| BESTOW n; |>|${olympus(`ECHO(${'f('.repeat(n)}1${')'.repeat(n)});`)}`,
    types: n => olympus(`ECHO(${'GOLD(SONG('.repeat(n)}1${'))'.repeat(n)});`),
    places: n => olympus(`GOLD a[1]; ECHO(${'a['.repeat(n)}0${']'.repeat(n)});`),
    braces: n => olympus(`GOLD a[] = ${'{'.repeat(n)}1${'}'.repeat(n)};`),
    arrays: n => olympus(`GOLD a${'[1]'.repeat(n)};`),
    'arrays of nothing': n => `QUEST f(GOLD a${'[]'.repeat(n)}) |<| |>|${olympus('')}`,
    fields: n => `CHEST A |<| A a = NONE; GOLD x; |>|${olympus(`A a; ECHO(a${'.a'.repeat(n)}.x);`)}`,
    quests: n => olympus(`QUEST<${'QUEST<'.repeat(n)}GOLD${'>'.repeat(n)}> f;`),
    comments: n => `${'?* '.repeat(n)}${'*? '.repeat(n)}${olympus('')}`,
    'chests in each other': n => `${some(n, i => `CHEST C${i} |<| ${i ? `C${i - 1} c;` : 'GOLD x;'} |>|`)}${olympus(`C${n - 1} c; ECHO(c.c.c.c.x);`)}`,
    'chests that double': () => `${some(60, i => `CHEST C${i} |<| ${i ? `C${i - 1} a; C${i - 1} b;` : 'GOLD x;'} |>|`)}${olympus('C59 c; ECHO(1);')}`,
    'copies without end': n => `QUEST f<T>(T x, GOLD n) |<| TRIAL (n > 0) |<| T a[1]; f(a, n - 1); |>| |>|${olympus(`f(1, ${n});`)}`,
    'copies that double': () => `${some(60, i => `QUEST g${i}<T>(T x) |<| ${i ? `T a[1]; g${i - 1}(a); g${i - 1}(x);` : ''} |>|`)}${olympus('g59(1);')}`,
    variables: n => olympus(some(n, i => `GOLD v${i} = ${i};`)),
    parameters: n => `QUEST f(${range(n).map(i => `GOLD p${i}`)}) |<| |>|${olympus(`f(${range(n).map(() => 1)});`)}`,
    numbers: n => olympus(`GOLD x = ${'9'.repeat(n)}; SILVER y = ${'9'.repeat(n)}.${'9'.repeat(n)}; ECHO(9 ^ 9 ^ 9 ^ ${'9'.repeat(n)});`),
    name: n => olympus(`GOLD ${'a'.repeat(n)} = 1; ECHO(${'a'.repeat(n - 1)}b);`),
    'text without an end': n => `"${'a'.repeat(n)}`,
    summons: n => `${some(n, i => `SUMMON "f${i}";`)}${olympus('')}`,
    starts: n => 'OLYMPUS |<| '.repeat(n),
    ends: n => '|>| '.repeat(n),
    'half a quest': n => olympus('QUEST a('.repeat(n)),
    noise: n => '@~\0\uffff🔥'.repeat(n)
  };
  test('too big for WebAssembly', () => {
    const many = (n, make) => olympus(range(n).map(make).join('\n'));
    for (const [source, message] of [
      [many(50_001, i => `GOLD v${i};`), 'OLYMPUS is too big to run'],
      [`SUMMON "basics"; QUEST f(GOLD b[]) |<| ${'b[b[b[b[0]]]] += b[b[b[0]]];'.repeat(63_000)} |>|${olympus('GOLD b[1]; f(b);')}`, 'f is too big to run'],
      [many(100_001, i => `ECHO("${i}");`), 'more than 100000 texts'],
      [PROGRAMS.parameters(101), 'A QUEST can have 100 parameters at most']
    ]) {
      const { errors, wasm } = compile(source);
      has(errors[0]?.message, message);
      equal(wasm, null);
    }
  });

  test('too big for the compiler', () => {
    throws(() => compile(olympus('ECHO(1 + 2 + 3 + 4 + 5 + 6);\n'.repeat(300_000))), /^This program is too big to compile$/);
  });

  for (const [name, program] of Object.entries(PROGRAMS)) {
    test(name, () => {
      // Just under and over the limit, and far over it
      for (const n of [390, 401, 5000]) {
        const source = program(n);
        const { errors, wasm } = compile(source);
        check(source);
        format(source);
        if (errors.length) {
          ok(errors.every(error => error.message && error.line > 0));
          continue;
        }
        try {
          runMythos(wasm, { echo() {}, offer: () => '' });
        } catch ({ message }) {
          match(message, FINE);
        }
      }
    });
  }
});
