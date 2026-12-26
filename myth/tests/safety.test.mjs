// Mistakes that C lets through. Mythos has to stop at each of them, either while
// compiling or with a message that has a line number.
import { compile, describe, equal, fails, has, olympus, play, prints, test, zip } from './tools.mjs';

const BIGGEST = 9223372036854775807n;
const SMALLEST = '-9223372036854775807 - 1';

describe('Held quest', () => {
  test('a quest that is not there yet', () => {
    fails(`QUEST early() REWARD GOLD |<|
            BESTOW go();
            |>|
            GOLD a = early();
            QUEST<GOLD> go = zero;
            QUEST zero() REWARD GOLD |<| BESTOW 0; |>|` + olympus('ECHO(a);'),
      'there is no QUEST in it yet', 2);
  });
});

describe('Number', () => {
  test('gold that does not fit', () => {
    for (const [before, sum] of [
      [`GOLD x = ${BIGGEST};`, 'x + 1'],
      [`GOLD x = ${SMALLEST};`, 'x - 1'],
      [`GOLD x = ${SMALLEST};`, 'x + -1'],
      [`GOLD x = ${SMALLEST};`, '-x'],
      [`GOLD x = ${SMALLEST};`, 'x / -1'],
      [`GOLD x = ${SMALLEST};`, 'x * -1'],
      [`GOLD x = ${SMALLEST};`, '-1 * x'],
      ['GOLD x = 4294967296;', 'x * 2147483648'],
      ['GOLD x = 3037000500;', 'x * x'],
      ['GOLD x = 10;', 'x ^ 19'],
      ['GOLD x = -2;', 'x ^ 65']
    ]) {
      fails(olympus(`${before}\nECHO(${sum});`), 'too big for GOLD', 3);
    }
    fails(olympus(`GOLD x = ${BIGGEST};\nx += 1;`), 'too big for GOLD', 3);
  });

  test('gold that just fits', () => {
    for (const [sum, answer] of [
      [`${BIGGEST - 1n} + 1`, BIGGEST], [`${SMALLEST} + 0`, -BIGGEST - 1n],
      [`(${SMALLEST}) * 1`, -BIGGEST - 1n], [`1 * (${SMALLEST})`, -BIGGEST - 1n],
      ['4294967296 * 2147483647', 4294967296n * 2147483647n],
      ['4294967296 * -2147483648', -BIGGEST - 1n], ['-2 ^ 63 + 0 * 1', null],
      ['(-2) ^ 63', -BIGGEST - 1n], ['2 ^ 62', 2n ** 62n], ['0 * 9223372036854775807', 0],
      ['(-1) ^ 1000001', -1], ['3037000499 ^ 2', 3037000499n ** 2n],
      ['1 ^ 9223372036854775807', 1], ['0 ^ 9223372036854775807', 0]
    ]) {
      if (answer === null) {
        fails(olympus(`ECHO(${sum});`), 'too big for GOLD', 2);
      } else {
        prints(olympus(`ECHO(${sum});`), [String(answer)]);
      }
    }
  });

  test('silver is always a number', () => {
    for (const [sum, message] of [
      ['10.0 ^ 400', 'too big for SILVER'], ['-(10.0 ^ 400)', 'too big for SILVER'],
      ['10.0 ^ 300 * 10.0 ^ 300', 'too big for SILVER'],
      ['10.0 ^ 300 / 10.0 ^ -300', 'too big for SILVER'],
      ['(-1.0) ^ 0.5', 'has no answer'], ['0.0 / 0', "Can't divide by zero"],
      ['SILVER("' + '9'.repeat(400) + '")', 'too big for SILVER']
    ]) {
      fails(olympus(`ECHO(${sum});`), message, 2);
    }
  });
});

describe('Loop', () => {
  test('counting to the end of gold', () => {
    prints(olympus(`
            CHRONO (GOLD i PAST ${BIGGEST - 1n} FUTURE ${BIGGEST}) |<| ECHO(i); |>|
            CHRONO (GOLD i PAST 1 - ${BIGGEST} FUTURE ${SMALLEST} DAY -5) |<| ECHO(i); |>|
            `), [String(BIGGEST - 1n), String(BIGGEST), String(1n - BIGGEST)]);
  });

  test('steps that get nowhere', () => {
    fails(olympus(
      'GOLD d;\nCHRONO (GOLD i PAST 1 FUTURE 3 DAY d) |<| |>|'), 'DAY is too small', 3);
    fails(olympus(
      'SILVER s = 10.0 ^ 20;\nCHRONO (SILVER i PAST s FUTURE s * 2) |<| |>|'),
      'DAY is too small', 3);
  });
});

describe('Pandora', () => {
  const CHEST = 'CHEST Box |<| GOLD n; Box next = NONE; PANDORA GOLD id = 1; |>|\n';

  const wrong = (source, messages = []) => {
    const errors = compile(CHEST + source).errors;
    equal(errors.length, messages.length, errors);
    for (const [error, message] of zip(errors, messages)) {
      has(error.message, message);
    }
  };

  test('not changed directly', () => {
    wrong('PANDORA GOLD A[] = {1};\nBox made;\nPANDORA Box B = made;\n' + olympus(
      'A[0] = 2; B.n = 1; B.next = NONE; OFFER(B.n); made.id = 2;'),
      Array(5).fill("is a PANDORA and can't be changed"));
  });

  test('not changed under another name', () => {
    const change = 'QUEST change(Box b) |<|\nBox c = b; c.next.n = 1; |>|\n';
    const pandora = 'Box made;\nPANDORA Box B = made;\n';
    wrong(pandora + olympus('Box c = B; c.n = 1;'),
      ["'B' is a PANDORA and can't be changed, but 'c' is changed on line 5"]);
    wrong(change + pandora + olympus('change(B);'),
      ["but 'b' is changed on line 3"]);
    wrong(change.replaceAll('b)', 'x)').replaceAll('= b', '= x')
      + 'QUEST through(Box b) |<| change(b); |>|\n' + pandora + olympus('through(B);'),
      ["but 'b' is changed on line 4"]);
    wrong(pandora + olympus('Box list[2]; list[0] = B;'), ["can't be stored"]);
    wrong('QUEST same(Box b) REWARD Box |<| BESTOW b; |>|\n' + pandora
      + olympus('Box c = same(B); c.n = 1;'), ["but 'b' is changed on line 2"]);
    wrong('Box made;\nPANDORA Box ALL[] = {made};\n' + olympus(
      'HERMES (Box b IN ALL) |<| b.n = 1; |>|'), ["but 'b' is changed on line 5"]);
  });

  test('reading is fine', () => {
    prints(CHEST + `
            QUEST total(Box first) REWARD GOLD |<|
              GOLD sum;
              PROPHECY (first != NONE) |<| sum += first.n; first = first.next; |>|
              BESTOW sum;
            |>|
            QUEST size(GOLD list[]) REWARD GOLD |<| GOLD n; HERMES (GOLD x IN list) |<| n += 1; |>| BESTOW n; |>|
            PANDORA GOLD A[] = {1, 2};
            ` + olympus(`
            Box made; made.n = 3; made.next = made.next;
            PANDORA Box B = made;
            PANDORA Box C = B;
            Box also = B;
            GOLD n = B.n; n += 1;
            ECHO(total(B) + also.n + C.n + n + size(A));
            `), ['15']);
  });

  test('the name of a chrono', () => {
    wrong(olympus('CHRONO (GOLD i PAST 1 FUTURE 3) |<| i = 1; OFFER(i); |>|'),
      Array(2).fill('counted by its CHRONO'));
    prints(CHEST + olympus(
      'GOLD i; CHRONO (i PAST 1 FUTURE 9) |<| i += 3; |>| ECHO(i);'), ['13']);
  });
});
