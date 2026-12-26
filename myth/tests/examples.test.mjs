// The programs in examples/ are the first ones people see, so they have to work.
import { readFileSync } from 'node:fs';
import * as path from 'node:path';
import { runMythos } from '../runner/mythos.mjs';
import { Files, quests } from '../page.mjs';
import { check, compile, describe, equal, EXAMPLES, has, match, ok, play, prints, ROOT, test } from './tools.mjs';

const EXPECTED = {
  hello: [[], ['Hello from Olympus!']],
  fizzbuzz: [[], ['1', '2', 'Fizz', '4', 'Buzz', 'Fizz', '7', '8', 'Fizz', 'Buzz',
    '11', 'Fizz', '13', '14', 'FizzBuzz']],
  guess: [['Vince', '3', '9', '7'], ['What is your name, hero?',
    'Guess a number from 1 to 10', 'Higher!', 'Guess a number from 1 to 10', 'Lower!',
    'Guess a number from 1 to 10', 'Vince found it in 3 tries']],
  quests: [[], ['10! = 3628800', 'Average: 87.5', '*', '**', '***', '****']],
  heroes: [[], [
    'Atalanta hits Achilles with a bow, 70 hp left',
    'Achilles hits Atalanta with a spear, 55 hp left',
    'Atalanta hits Achilles with a bow, 40 hp left',
    'Achilles hits Atalanta with a spear, 10 hp left',
    'Atalanta hits Achilles with a bow, 10 hp left',
    'Achilles hits Atalanta with a spear, 0 hp left',
    'Achilles wins!']],
  sorting: [[], ['Before: 42 7 19 3 88 1 ', 'After:  1 3 7 19 42 88 ']],
  voyage: [[], ['Argo is 480 miles from home', 'Argo is 1680 miles from home',
    'Argo is 1960 miles from home', 'The longest leg took 30 of 49 days']],
  calculator: [[], ['2 + 3 = 5', '2 * 3 = 6', '1 + 2 + 3 + 4 = 10',
    '1 * 2 * 3 * 4 = 24', '20 + 22 = 42']],
  linked_list: [[], ['1. Troy', '2. Ogygia', '3. Ithaca']]
};

const files = EXAMPLES;

describe('Examples', () => {
  test('every example', () => {
    for (const [name, source] of Object.entries(files)) {
      const { errors, warnings } = check(source, name, files);
      equal([errors, warnings], [[], []], name);
    }
    const programs = Object.keys(files).filter(name => files[name].includes('OLYMPUS |<|'));
    equal(programs.sort(), [...Object.keys(EXPECTED), 'odyssey', 'dice', 'notes', 'weather'].sort());
    for (const [name, [inputs, lines]] of Object.entries(EXPECTED)) {
      prints(files[name], lines, { inputs, files });
    }
  });

  // Runs one that needs a computer, and gives what it shows.
  const use = (name, allowed, ...inputs) => {
    const lines = [];
    const { wasm } = compile(files[name], name, files, undefined, process.env.MYTH_WAY);
    runMythos(wasm, {
      echo: text => lines.push(text),
      offer: () => inputs.shift(),
      call: (quest, values) => allowed[quest](...values)
    });
    return lines;
  };

  test('notes', () => {
    const allowed = quests(new Files());
    const today = allowed['std.time.now']().slice(0, 10);
    const lines = use('notes', allowed, 'feed Cerberus', ' buy milk ', '1', '', 'Stop');
    equal(lines.at(-1), `  1. buy milk (${today})`);
    equal(use('notes', allowed, '1', 'stop'), [`  1. buy milk (${today})`,
      'Type a note, the number of one that is done, or stop', '  There are no notes yet']);
  });

  test('dice', () => {
    const saved = new Files();
    for (let i = 0; i < 3; i++) {
      const lines = use('dice', quests(saved), '', '', '');
      match(lines[2], /^  You: \[[1-6]\] \[[1-6]\] = \d+$/);
      match(lines.at(-1), /best score/);
      ok(Number(saved.read('dice-best.txt')) >= Number(/\d+/.exec(lines.at(-3))));
    }
  });

  test('weather', () => {
    const allowed = {
      'std.http.get': address => {
        if (address.includes('geocoding')) {
          return address.endsWith('name=New%20York')
            ? '{"results": [{"name": "New York", "latitude": 40.7, "longitude": -74.0, "country": "USA"}]}' : '{}';
        }
        match(address, /&latitude=40\.7&longitude=-74\.0$/);
        return '{"current": {"temperature_2m": -1.5, "wind_speed_10m": 8}}';
      }
    };
    equal(use('weather', allowed, 'New York'),
      ['Which city?', 'New York, USA', '  -1.5 degrees Celsius', '  8 km/h wind']);
    equal(use('weather', allowed, 'Atlantis').at(-1), 'There is no city named Atlantis');
  });

  // The one that shows everything, so it has to use everything.
  test('odyssey', () => {
    const tokens = ['odyssey', 'crew', 'monsters'].flatMap(name => compile(files[name], name, files).tokens);
    const used = tokens.map(token => token.value);
    // Every word and sign that is in the list of the language, see lexer.rs
    const lexer = readFileSync(path.join(ROOT, 'myth/src/lexer.rs'), 'utf8');
    const all = [...lexer.matchAll(/^ {4}\w+ "([A-Z_]+)" "/gm)].map(found => found[1]).filter(kind => kind !== 'COMMENT');
    ok(all.length > 60);
    const kinds = new Set(tokens.map(token => token.type));
    equal(all.filter(kind => !kinds.has(kind)), []);
    for (const word of ['BLESSED', 'CURSED', 'GEMINI', 'MEASURE', 'LEAST', 'GREATEST', 'ABSOLUTE', 'ROUND', 'ROOT',
      'TOTAL', 'SORT', 'FIND', 'REPEAT']) has(used, word);

    const run = (...inputs) => {
      const { error, output } = play(files.odyssey, inputs, { files });
      equal(error, null);
      return output;
    };
    const lines = run('Circe', 'BSBS', '3', '2');
    has(lines, 'What an honor, Circe!');
    has(lines, 'Last on board: Elpenor');
    has(lines, 'That is not one of them');
    const [left, home] = [lines.indexOf('Who left:'), lines.indexOf('Who came home:')];
    ok(lines.slice(left + 1, home).every(line => line.includes('\t100 hp')));
    ok(!lines.slice(home + 1, home + 4).every(line => line.includes('\t100 hp')));
    has(lines, 'Points are GOLD, an average is SILVER');
    has(lines, 'Rich: BLESSED, captain: Circe, letters: 5');
    equal(run('', '?', '1').at(-1), 'Try other weapons');
  });
});
