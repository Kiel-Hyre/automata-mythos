// The libraries in library/std. What they ask of the computer is in
// computer.test.mjs.
import { readFileSync } from 'node:fs';
import * as path from 'node:path';
import { Files, quests } from '../page.mjs';
import { QUESTS } from '../runner/computer.mjs';
import { check, compile, describe, equal, fails, has, LIBRARY, olympus, play, prints, range, ROOT, test } from './tools.mjs';

const STD = 'SUMMON "std.files"; SUMMON "std.os"; SUMMON "std.string" AS s; SUMMON "std.http"; SUMMON "basics";' +
  'SUMMON "std.time"; SUMMON "std.math" AS math; SUMMON "std.random" AS random; SUMMON "std.list" AS list; SUMMON "std.json" AS json;';

/** Each pair is a value and how it is shown. */
const shows = (...pairs) => prints(
  STD + olympus(pairs.map(([value]) => `ECHO(${value});\n`).join('')), pairs.map(([, shown]) => shown));

describe('std.string', () => {
  test('text', () => {
    shows(
      ['s.upper("héllo 1")', 'HÉLLO 1'], ['s.lower("ÀB")', 'àb'], ['s.trim(" \\n a b\\t ")', 'a b'],
      ['s.find("a🔥bcb", "b")', '2'], ['s.find("abc", "d")', '-1'], ['s.find("abc", "")', '0'],
      ['s.contains("abc", "bc")', 'BLESSED'], ['s.contains("abc", "cb")', 'CURSED'],
      ['s.starts("abc", "ab")', 'BLESSED'], ['s.starts("abc", "bc")', 'CURSED'],
      ['s.ends("abc", "bc")', 'BLESSED'], ['s.ends("abc", "ab")', 'CURSED'],
      ['s.replace("a.b.c", ".", "$&")', 'a$&b$&c'], ['s.part("a🔥bcd", 1, 2)', '🔥b'],
      ['s.part("abc", 1, 9223372036854775807) + s.part("abc", 3, 1)', 'bc'],
      ['s.repeat("ab", 3) + s.repeat("ab", 0)', 'ababab']);
  });

  test('arrays', () => {
    shows(
      ['MEASURE(s.split("a,b,,c", ","))', '4'], ['s.split("a,b", ",")[1]', 'b'],
      ['MEASURE(s.split("", ","))', '1'], ['MEASURE(s.split("", ""))', '0'], ['s.split("a🔥", "")[1]', '🔥'],
      ['s.join(s.split("a b c", " "), "--")', 'a--b--c'], ['s.join(s.split("", ""), ",")', '']);
  });

  test('mistakes', () => {
    for (const [call, message] of Object.entries({
      's.part("abc", 4, 1)': 'There is no place 4 in a text of 3 characters',
      's.part("abc", -1, 1)': 'There is no place -1', 's.part("abc", 0, -1)': "can't have a size of -1",
      's.replace("a", "", "b")': 'the old one is empty', 's.repeat("a", -1)': "can't be repeated -1 times",
      's.repeat("abc", 9223372036854775807)': 'ran out of memory'
    })) {
      fails(STD + olympus(`\nECHO(${call});`), message, 3);
    }
  });

  test('the line is the one in your own file', () => {
    fails(STD + olympus('ECHO("");\nstd.files.write("a", s.upper("b"));'),
      "std.files.write doesn't work here", 3);
    fails(STD + olympus('QUEST f = std.files.write;\nf("", "");'), "doesn't work here", 3);
    fails('SUMMON "io";' + olympus('ECHO(all(""));'), "doesn't work here", 2, { file: 5, files: {
      io: 'SUMMON "std.files";\nQUEST all(SONG a) REWARD SONG |<| std.files.write(a, a); BESTOW a; |>|'} });
  });

  // What comes from outside is given back too, and never too early.
  test('memory', () => {
    // Looking for memory at every chance takes long, see stress.test.mjs
    const rounds = process.env.MYTH_WAY === 'stressed' ? 30 : 3000;
    prints(STD + olympus(`
            GOLD total; SONG all[];
            CHRONO (GOLD i PAST 1 FUTURE ${rounds}) |<|
              all = std.files.lines(s.repeat("line " + i + "|", 200)); total += MEASURE(all);
              TRIAL (all[199] != "line " + i) |<| ECHO("lost"); |>|
            |>|
            ECHO(total + all[0]);`.replaceAll('SONG all[];', 'SONG all[] = std.files.lines("");')), [`${rounds * 200}line ${rounds}`]);
  });
});

/** A number with all of its digits, and without an e */
const digits = x => {
  const [, whole, part = '', power] = /^(\d)(?:\.(\d+))?e([+-]\d+)$/.exec(x.toExponential());
  const all = whole + part;
  if (power < 0) return `0.${'0'.repeat(-power - 1)}${all}`;
  return all.length > +power + 1 ? `${all.slice(0, +power + 1)}.${all.slice(+power + 1)}` : `${all}${'0'.repeat(power - all.length + 1)}.0`;
};

describe('std.math and others', () => {
  test('math', () => {
    shows(
      ['math.floor(2.7) + " " + math.floor(-2.1)', '2 -3'], ['math.ceiling(2.1) + " " + math.ceiling(-2.9)', '3 -2'],
      ['math.round(2.5) + " " + math.round(-2.5) + " " + math.round(0.4)', '3 -3 0'], ['math.root(16)', '4.0'],
      ['math.sin(math.PI / 2)', '1.0'], ['math.cos(0)', '1.0'], ['math.round(math.tan(math.PI / 4) * 1000)', '1000'],
      ['math.degrees(math.asin(1))', '90.0'], ['math.degrees(math.acos(0))', '90.0'], ['math.atan(0)', '0.0'],
      ['math.degrees(math.angle(1, 0))', '90.0'], ['math.log(math.E)', '1.0'], ['math.log10(1000)', '3.0'],
      ['math.degrees(math.radians(45))', '45.0'], ['math.divisor(-12, 18)', '6'], ['math.divisor(0, 5)', '5'],
      ['"" + math.prime(1) + math.prime(2) + math.prime(9) + math.prime(97)', 'CURSEDBLESSEDCURSEDBLESSED'],
      ['math.prime(1000003)', 'BLESSED']);
    for (const [call, message] of Object.entries({ 'math.root(-1)': 'A number below 0 has no root, and this is -1.0', 'math.log(0)': 'Only a number above 0 has a log', 'math.asin(2)': 'only works from -1 to 1',
        'math.floor(2.0 ^ 70)': 'too big for GOLD' })) {
      fails(STD + olympus(`ECHO(${call});`), message, 2);
    }
  });

  test('the root is as exact as the one of the processor', () => {
    const numbers = [5e-324, 1e-310, 1.7e308, 0.1, 2, 3, 4, 99999999, 1e16 + 2];
    for (let i = 1; i < 3000; i++) numbers.push(Math.random() * 10 ** (i % 60 - 30), i * i);
    const same = numbers.map(x => `ECHO(math.root(${digits(x)}) == ${digits(Math.sqrt(x))});`);
    const { output, error } = play(STD + olympus(same.join('\n')));
    equal(error, null);
    equal(numbers.filter((x, i) => output[i] !== 'BLESSED'), []);
  });

  test('the row of numbers is MRG32k3a', () => {
    const clock = 1_800_000_000_123n;
    const { output, error } = play('SUMMON "std.random";' + olympus(
      'CHRONO (GOLD i PAST 1 FUTURE 500) |<| ECHO(std.random.number(0, 4294967086)); ECHO(std.random.chance()); |>|'),
    [], { call: () => clock });
    equal(error, null);
    let seed = clock;
    const state = Array.from({ length: 6 }, (_, i) => {
      seed = (seed % 2147483647n * 48271n + seed / 2147483647n + BigInt(i)) % 2147483647n;
      return seed + 1n;
    });
    const [a, b] = [state.slice(0, 3), state.slice(3)];
    const mod = (x, m) => ((x % m) + m) % m;
    const next = () => {
      const [first, second] = [mod(1403580n * a[1] - 810728n * a[0], 4294967087n), mod(527612n * b[2] - 1370589n * b[0], 4294944443n)];
      a.splice(0, 3, a[1], a[2], first);
      b.splice(0, 3, b[1], b[2], second);
      return mod(first - second, 4294967087n);
    };
    for (let i = 0; i < 20; i++) next();
    for (let i = 0; i < 1000; i += 2) {
      equal(output[i], String((next() / 2n * 4294967087n + next()) % 4294967087n));
      const chance = Number(next() / 32n * 67108864n + next() / 64n) / 2 ** 53;
      equal(Math.abs(Number(output[i + 1]) - chance) < 0.00001, true);
    }
  });

  test('random', () => {
    prints(STD + olympus(`
            GOLD seen[6]; GOLD low; SILVER chance; GOLD coins;
            CHRONO (GOLD i PAST 1 FUTURE 2000) |<|
              GOLD die = random.number(1, 6); seen[die - 1] += 1;
              TRIAL (random.number(-3, -3) != -3) |<| low += 1; |>|
              chance = random.chance(); TRIAL (chance < 0 OR chance >= 1) |<| low += 1; |>|
              TRIAL (random.coin()) |<| coins += 1; |>|
            |>|
            HERMES (GOLD times IN seen) |<| TRIAL (times < 200) |<| low += 1; |>| |>|
            ECHO(low + " " + TOTAL(seen) + " " + (coins > 800 AND coins < 1200));
            GOLD wide = random.number(-9223372036854775807, 9223372036854775807);
            SONG names[] = {"a", "b", "c", "d"}; random.shuffle(names); ECHO(MEASURE(random.pick(names)));
            list.sort(names); ECHO(s.join(names, "") + (wide == wide + 0));`), ['0 2000 BLESSED', '1', 'abcdBLESSED']);
    fails(STD + olympus('ECHO(random.number(2, 1));'), 'There is no number from 2 to 1', 2);
    fails(STD + olympus('GOLD none[0];\nECHO(random.pick(none));'), 'There is no number from 0 to -1', 3);
  });

  test('json', () => {
    const data = String.raw`"{\"a\": {\"b\": [1.5, \"é\", null, {}]}, \"c.d\": 1}"`;
    shows(...[
      ['get(J, "a.b.1")', 'é'], ['get(J, "a.b.0")', '1.5'], ['get(J, "a.b")', '[1.5, "é", null, {}]'],
      ['size(J, "a.b")', '4'], ['has(J, "a.b.2")', 'BLESSED'], ['has(J, "a.x.y")', 'CURSED'],
      ['has(J, "a.toString")', 'CURSED'], ['has("[]", "")', 'BLESSED'], [String.raw`quote("a\"b")`, String.raw`"a\"b"`]].map(([call, shown]) => [`json.${call}`.replaceAll('J', data), shown]));
    for (const [call, message] of Object.entries({ 'get("{", "")': 'not JSON, look at character 2', 'get("{}", "a")': 'nothing at "a"', 'size("{}", "")': 'no list at ""' })) {
      fails(STD + olympus(`ECHO(json.${call});`), message, 2);
    }
  });

  test('dates', () => {
    const numbers = [...range(-719162, 2932897, 99991), ...range(-800, 800, 37), 2932896, 10956, 11016, 11017, 19782];
    shows(...numbers.map(n => {
      const date = new Date(n * 86400000);
      const day = date.toISOString().slice(0, 10);
      const name = date.toLocaleDateString('en', { weekday: 'long', timeZone: 'UTC' });
      return [`std.time.later("1970-01-01", ${n}) + " " + std.time.weekday("${day}") + " " + std.time.days("${day}", "1970-01-01")`, `${day} ${name} ${-n}`];
    }));
    shows(['std.time.days("2024-03-01", "2024-02-01 10:00:00")', '-29']);
    for (const [call, message] of Object.entries({ 'weekday("31-12-2026")': '"31-12-2026" is not a date like 2026-12-31', 'weekday("2026-02-29")': 'not a date',
        'days("", "2026-01-01")': '"" is not a date', 'weekday("0000-01-01")': 'not a date', 'weekday("2026-13-01")': 'not a date',
        'later("2026-01-01", 9223372036854775807)': 'too far away', 'later("0001-01-01", -1)': 'too far away' })) {
      fails(STD + olympus(`ECHO(std.time.${call});`), message, 2);
    }
  });

  test('encode', () => {
    const text = 'aZ09-_.~ /é&🔥€%\u07ff\u0800\uffff';
    shows([`std.http.encode("${text}")`, encodeURIComponent(text)]);
  });

  // The same decimals as the ones of JavaScript, but for the last one or two.
  test('exact', () => {
    const values = [...range(-70, 71, 3).map(n => n / 7), 1e-9, 0.5, 1, 100, 12345.678, 999999.5];
    const pairs = (names, all) => names.flatMap(name => all.map(x => [name, x]));
    const cases = [
      ...pairs(['sin', 'cos', 'tan', 'atan'], values),
      ...pairs(['asin', 'acos'], [-1, -0.99, -0.5, -1e-5, 0, 0.3, 0.7, 1]),
      ...pairs(['log', 'log10'], [1e-300, 0.001, 0.7, 1, 1.5, 2, 12345, 1e300])
    ];
    // Every digit, because Mythos has no 1e-9
    const digits = x => {
      const [, sign, whole, part = '', power = '0'] = /^(-?)(\d+)\.?(\d*)(?:e(.*))?$/.exec(String(x));
      const at = whole.length + Number(power);
      const front = '0'.repeat(Math.max(0, 1 - at)) + whole + part;
      const point = Math.max(at, 1);
      const all = front.padEnd(point + 1, '0');
      return `${sign}${all.slice(0, point)}.${all.slice(point)}`;
    };
    const lines = cases.map(([name, x]) => `ECHO(near(math.${name}(${digits(x)}), ${digits(Math[name](x))}));\n`).join('');
    const near = 'QUEST near(SILVER a, SILVER b) REWARD FATE |<| BESTOW ABSOLUTE(a - b) <= ABSOLUTE(b) / 1000000000000000; |>|';
    prints(STD + near + olympus(lines), cases.map(() => 'BLESSED'));
  });

  test('letters', () => {
    const plain = [...range(32, 304), ...range(306, 329), ...range(330, 383), 902, 904, ...range(945, 975),
      ...range(1024, 1154), ...range(1162, 1216), ...range(1232, 1328), ...range(7680, 7830), ...range(7840, 7936)].map(n => String.fromCodePoint(n)).filter(one => !'"\\ßµŉſĸ'.includes(one));
    const text = plain.join('');
    shows([`s.upper("${text}")`, text.toUpperCase()], [`s.lower("${text}")`, plain.map(one => one.toLowerCase()).join('')]);
    shows(...[65, 127, 128, 2047, 2048, 65535, 65536, 1114111].map(n => [`s.code("${String.fromCodePoint(n)}") + s.letter(${n})`, `${n}${String.fromCodePoint(n)}`]));
    for (const [call, message] of Object.entries({ 's.letter(55296)': 'no character with number 55296', 's.letter(-1)': 'number -1',
        's.letter(1114112)': 'number 1114112', 's.code("")': 'There is no item 0 here' })) {
      fails(STD + olympus(`ECHO(${call});`), message, 2);
    }
  });
});

describe('std.list', () => {
  test('list', () => {
    prints(STD + `
            CHEST Hero |<| SONG name; GOLD hp; |>|
            QUEST hero(SONG name, GOLD hp) REWARD Hero |<| Hero h; h.name = name; h.hp = hp; BESTOW h; |>|
            QUEST weaker(Hero a, Hero b) REWARD FATE |<| BESTOW a.hp < b.hp; |>|
            QUEST nameOf(Hero h) REWARD SONG |<| BESTOW h.name; |>|
            QUEST isEven(GOLD n) REWARD FATE |<| BESTOW n % 2 == 0; |>|
            QUEST text(GOLD n) REWARD SONG |<| BESTOW SONG(n); |>|
            QUEST show(GOLD numbers[]) |<| ECHO(s.join(list.change(numbers, text), " ")); |>|
            ` + olympus(`
            GOLD n[] = {5, 3, 9, 3, -1, 8}; list.sort(n); show(n); list.reverse(n); show(n);
            show(list.add(n, 7)); show(list.without(n, 0)); show(list.without(n, 5)); show(list.part(n, 1, 2));
            show(list.keep(n, isEven)); ECHO(list.find(n, 3) + " " + list.find(n, 4) + " " + list.contains(n, 9));
            SONG names[] = {"b", "a"}; list.sort(names); ECHO(names[0] + list.find(names, "b"));
            Hero crew[] = {hero("Ajax", 9), hero("Circe", 2), hero("Zeus", 5)}; list.sortBy(crew, weaker);
            ECHO(s.join(list.change(crew, nameOf), ","));
            GOLD none[0]; list.sort(none); list.reverse(none); show(none); show(list.add(none, 1));
            GOLD odd[] = {1, 2, 3}; list.reverse(odd); show(odd);`),
      ['-1 3 3 5 8 9', '9 8 5 3 3 -1', '9 8 5 3 3 -1 7', '8 5 3 3 -1', '9 8 5 3 3', '8 5', '8', '3 -1 BLESSED',
      'a1', 'Circe,Zeus,Ajax', '', '1', '3 2 1']);
    fails(STD + olympus('GOLD n[1]; n = list.without(n, 0); n = list.without(n, 0);'), "can't have a size of -1", 2);
  });

  test('a long list', () => {
    prints(STD + olympus(`
            GOLD many[20000];
            CHRONO (GOLD i PAST 0 FUTURE 19999) |<| many[i] = i * 7919 % 10007; |>|
            list.sort(many); list.sort(many); GOLD wrong;
            CHRONO (GOLD i PAST 1 FUTURE 19999) |<| TRIAL (many[i] < many[i - 1]) |<| wrong += 1; |>| |>|
            ECHO(wrong);`), ['0']);
  });
});

describe('Libraries', () => {
  const messages = (...given) => check(...given).errors.map(error => error.message);

  test('what to summon', () => {
    for (const [body, message] of Object.entries({
      'ECHO(std.files.read(""));': 'Write SUMMON "std.files"; at the top to use std.files.read',
      'ECHO(upper(""));': 'upper is in std/string.myth. Write SUMMON "std.string"; at the top ' +
        'and write std.string.upper',
      'ECHO(std.file.read(""));': "'std' is a folder. Say which file in it, like std.files",
      'ECHO(name);': "'name' is not declared"
    })) {
      equal(messages(olympus(body)), [message]);
    }
    for (const [summon, message] of Object.entries({
      std: '\'std\' is a folder. Say which file in it, like SUMMON "std.files";',
      'std.fils': "There is no file named 'std/fils.myth'. Did you mean 'std.files'?"
    })) {
      equal(messages(`SUMMON "${summon}";` + olympus('')), [message]);
    }
  });

  test('names', () => {
    for (const summon of ['"std.os"', '"std/os"', '"std/os.myth"', '"std\\\\os"', '"std.os" AS std']) {
      const result = check(`SUMMON ${summon};` + olympus(
        summon.includes('AS') ? 'ECHO(std.name());' : 'ECHO(std . os.name());'));
      equal(result.errors, [], summon);
    }
    equal(messages('SUMMON "std.os" AS os;' + olympus('ECHO(std.os.name());')), ['std/os.myth is called os here, so write os.name']);
    has(messages('SUMMON "std.os";' + olympus('GOLD std = 1; ECHO(std + std.os.name());'))[0], "'std' already stands for a folder");
    // A file of your own can be in a folder too
    const files = { 'monsters.sea': 'CHEST Fish |<| GOLD hp = 3; |>| GOLD count; QUEST swim(Fish f) |<| count += 1; |>|' };
    const sea = check('SUMMON "monsters.sea";' + olympus(`
            monsters.sea.Fish f; monsters.sea.swim(f); ECHO(f.hp + monsters.sea.count);`), 'main', files);
    equal([sea.errors, sea.warnings], [[], []]);
    // And a variable can have the name of a file that isn't in one
    equal(messages('SUMMON "crew";' + olympus('Man crew; ECHO(crew.name + MEN);'),
      'main', { crew: 'CHEST Man |<| SONG name; |>| GOLD MEN = 1;' }), []);
  });

  test('a quest without a block', () => {
    equal(messages('QUEST f(GOLD n) REWARD GOLD;' + olympus('ECHO(f(1));')), ['Say what f does in a block after it: |<| ... |>|']);
  });

  test('every quest is there', () => {
    equal(compile(STD + olympus('')).errors, []);
    const runtime = readFileSync(path.join(ROOT, 'myth/src/runtime.txt'), 'utf8');
    const outside = [];
    for (const [file, source] of Object.entries(LIBRARY)) {
      for (const [, quest] of source.matchAll(/^QUEST (\w+)\([^|]*?;/gm)) {
        if (!runtime.includes(`func $${file}.${quest} `)) outside.push(`${file}.${quest}`);
      }
    }
    // What isn't in the runtime has to be at both places that programs run in
    equal(outside.sort(), Object.keys(QUESTS).sort());
    equal(outside.sort(), Object.keys(quests(new Files())).sort());
  });
});
