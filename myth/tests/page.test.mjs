// Programs that run for the web page, so ones of people you don't know.
import { spawn } from 'node:child_process';
import * as path from 'node:path';
import { answer, Files, quests } from '../page.mjs';
import { describe, equal, has, match, ok, olympus, ROOT, test, throws } from './tools.mjs';

const MYTH = path.join(ROOT, 'myth');

/** What the page gets back from one request. */
function ask(request, ...answers) {
  const messages = [];
  answer(request, { send: message => messages.push(message), ask: () => answers.shift() });
  return messages;
}
const run = (source, more = {}, ...answers) => ask({ action: 'run', source, ...more }, ...answers).slice(1);

describe('Compiling', () => {
  test('a good program', () => {
    const [found, ...rest] = ask({ action: 'compile', source: olympus('ECHO("hi");') });
    equal([found.success, found.errors, found.warnings, found.data.files, found.data.syntax, rest], [true, [], [], ['main'], true, []]);
    equal(Buffer.from(found.data.wasm, 'base64').subarray(0, 4).toString('latin1'), '\0asm');
    ok(found.data.wat.startsWith('(module'));
    equal(found.data.lexical[0], { type: 'OLYMPUS', value: 'OLYMPUS', description: 'reserved word', lineno: 1, char_line: 1 });
  });

  test('steps', () => {
    const steps = source => ask({ action: 'compile', source })[0].data.steps.map(step => [step.name, step.detail, step.success]);
    const [found] = ask({ action: 'compile', source: olympus('') });
    const size = Buffer.from(found.data.wasm, 'base64').length;
    equal(steps(olympus('')), [
      ['Lexer', '3 tokens', true], ['Parser', 'syntax tree with 1 node', true],
      ['Checker', 'names and types fit', true], ['Optimizer', 'nothing to improve', true],
      ['Code generator', `${size} bytes of WebAssembly`, true]]);
    equal(steps(olympus('ECHO(x + y);')).slice(2), [['Checker', '2 errors', false]]);
    equal(steps(olympus('GOLD = 1;')).slice(1), [['Parser', '1 error', false]]);
    equal(steps('@'), [['Lexer', '1 error', false]]);
    ok(found.data.steps.every(step => step.milliseconds >= 0));
  });

  test('a bad program', () => {
    const [found] = ask({ action: 'compile', source: `\n\n  ${olympus('ECHO(x);')}` });
    equal(found.errors, [{ code: 'semantic', file: 'main', line: 4, char_line: 6, message: "'x' is not declared" }]);
    equal([found.success, found.data.syntax, found.data.wasm, found.data.lexical[0].char_line], [false, true, null, 3]);
    equal(ask({ action: 'compile', source: 'OLYMPUS' })[0].data.syntax, false);
    has(ask({ action: 'compile' })[0].errors[0].message, 'OLYMPUS');
  });

  test('checking and tidying', () => {
    const [found] = ask({ action: 'check', source: olympus('GOLD x;') });
    equal([found.success, found.data, found.warnings[0].message], [true, null, "'x' is never used"]);
    equal(ask({ action: 'format', source: 'OLYMPUS|<|ECHO( 1 );|>|' })[0].data, { formatted: 'OLYMPUS |<|\n  ECHO(1);\n|>|\n' });
    const [wrong] = ask({ action: 'format', source: 'OLYMPUS|<|' });
    equal([wrong.success, wrong.data], [false, { formatted: null }]);
  });
});

describe('Running for the page', () => {
  test('a program', () => {
    const events = run('SUMMON "std.files"; ' + olympus(`
      SONG who; OFFER(who); ECHO("Hi " + who + std.files.read("a.txt")); std.files.write("new.txt", "1"); OFFER(who);
      std.files.write("b/c.txt", who); std.files.remove("old.txt"); std.files.append("a.txt", "?");`),
    { saved: { 'a.txt': '!\n', 'old.txt': '', 'same.txt': 'x' } }, 'Zoë "', '');
    equal(events, [
      { type: 'offer', saved: {} }, { type: 'echo', text: 'Hi Zoë "!\n' }, { type: 'offer', saved: { 'new.txt': '1' } },
      { type: 'done', saved: { 'b/c.txt': '', 'old.txt': null, 'a.txt': '!\n?' } }]);
  });

  test('a program that does not compile', () => {
    equal(ask({ action: 'run', source: olympus('ECHO(x);') }).length, 1);
  });

  test('a program that fails', () => {
    equal(run('SUMMON "io";' + olympus('ECHO(half(0));'), {
      name: 'play', files: { io: 'QUEST half(GOLD n) REWARD GOLD |<|\nBESTOW 1 / n; |>|' }
    }), [{ type: 'failed', message: "Can't divide by zero", file: 'io', line: 2, char_line: 10, saved: {} }]);
    for (const saved of [{ '../a': '' }, { a: 'x'.repeat(600_000), b: 'x'.repeat(600_000) }]) {
      equal(run(olympus(''), { saved })[0].type, 'failed');
    }
  });

  test('nothing of the computer', () => {
    for (const [file, call, message] of [
      ['std.http', 'std.http.get("http://localhost")', 'turned off here'], ['std.http', 'std.http.post("http://localhost", "")', 'turned off here'],
      ['std.http', 'std.http.status("http://localhost")', 'turned off here'], ['std.os', 'std.os.variable("PATH")', "can't be read here"],
      ['std.files', 'std.files.read("/etc/passwd")', "can't be used here"]
    ]) {
      const [event] = run(`SUMMON "${file}";${olympus(`ECHO(${call});`)}`);
      has(event.message, message);
      equal(event.line, 2);
    }
    equal(run('SUMMON "std.os";' + olympus('ECHO(std.os.folder());'))[0].text, '/');
  });

  test('showing too much', () => {
    let events = run(olympus('PROPHECY (BLESSED) |<| ECHO("x"); |>|'));
    equal([events.length, events.at(-1).message], [10_001, 'Stopped after 10,000 lines. Does a loop never end?']);
    events = run(olympus('SONG s = "0123456789"; CHRONO (GOLD i PAST 1 FUTURE 15) |<| s += s; |>| PROPHECY (BLESSED) |<| ECHO(s); |>|'));
    equal([events.length, events.at(-1).message], [4, 'Stopped, because this shows more than 1,000,000 characters']);
  });

  test('using too much memory', () => {
    for (const body of ['GOLD a[8000000]; GOLD b[8000000];', 'SONG s = "x"; PROPHECY (BLESSED) |<| s += s; |>|', 'GOLD a[9223372036854775807];']) {
      const [event] = run(olympus(body));
      match(event.message, /ran out of memory|can't have a size/);
    }
  });

  test('sleeping too long', () => {
    const [event] = run('SUMMON "std.time";' + olympus('std.time.sleep(5001);'));
    has(event.message, '5000 milliseconds at most');
  });
});

describe('Files in memory', () => {
  test('they work like real ones', () => {
    const files = new Files({ 'a/b.txt': 'één\n' });
    files.append('a/b.txt', 'two');
    files.append('new.txt', '');
    equal(files.read('a/b.txt'), 'één\ntwo');
    equal([files.list(''), files.list('.'), files.list('a'), files.list('a/')], [['a/', 'new.txt'], ['a/', 'new.txt'], ['b.txt'], ['b.txt']]);
    equal(['a', 'a/b.txt', 'b.txt'].map(name => files.exists(name)), [true, true, false]);
    for (const [work, message] of [
      [() => files.read('no.txt'), /There is no file or folder "no.txt"/], [() => files.read('a'), /it is a folder/],
      [() => files.remove('a'), /is a folder/], [() => files.remove('no.txt'), /There is no file/], [() => files.list('no'), /There is no folder/],
      [() => files.write('a', ''), /it is a folder/], [() => files.write('new.txt/x', ''), /not a folder/]
    ]) throws(work, message);
    files.remove('a/b.txt');
    equal([files.exists('a'), files.changes(), files.changes()], [false, { 'new.txt': '', 'a/b.txt': null }, {}]);
  });

  test('only plain names', () => {
    const files = new Files();
    for (const name of ['../secret.txt', '..', 'a/../../secret.txt', '..\\secret.txt', '/etc/passwd', 'C:/Windows', 'C:secret.txt', '//server/share',
      './../secret.txt', '...', 'a/./b', 'con', 'NUL.txt', 'a:b', 'a.txt ', 'a.', '~', '.env', 'a\0b', 'a\nb', 'a//b', 'a/b/c/d/e/f', 'a'.repeat(61), '']) {
      for (const quest of ['read', 'write', 'append', 'exists', 'remove']) {
        throws(() => files[quest](name, 'x'), /can't be used here/);
      }
      if (name) throws(() => files.list(name), /can't be used here/);
    }
    for (const name of ['__proto__', 'constructor', 'toString']) {
      equal(files.exists(name), false);
      files.write(name, 'x');
      equal(files.read(name), 'x');
    }
    equal(files.list('').length, 3);
  });

  test('there is an end to it', () => {
    const files = new Files();
    const half = 'x'.repeat(500_000);
    files.write('a', half);
    files.write('b', half);
    files.write('b', half); // in its place, so no bigger
    throws(() => files.write('c', 'y'), /only room for 50 files here, and 1,000,000 bytes/);
    throws(() => files.append('a', 'y'), /only room/);
    files.remove('b');
    for (let i = 0; i < 49; i++) files.write(`${i}`, '');
    throws(() => files.write('one more', ''), /only room/);
    files.write('3', 'é'.repeat(250_000));
    throws(() => files.write('4', 'x'), /only room/);
  });

  test('the names of the library only', () => {
    const allowed = quests(new Files());
    equal(Object.keys(allowed).filter(name => !name.startsWith('std.')), []);
  });
});

describe('The locked process', () => {
  const LOCKS = ['--permission', `--allow-fs-read=${MYTH}`, '--max-old-space-size=256'];

  /** Starts one like the page does, and gives all that it sends. */
  const start = (options, lines) => new Promise(resolve => {
    const child = spawn(process.execPath, [...options, path.join(MYTH, 'locked.mjs')], { env: {}, stdio: 'pipe' });
    let [out, err] = ['', ''];
    child.stdout.on('data', part => { out += part; });
    child.stderr.on('data', part => { err += part; });
    child.on('exit', code => resolve({ code, err, sent: out.trim().split('\n').filter(Boolean).map(line => JSON.parse(line)) }));
    child.stdin.end(lines.map(line => `${JSON.stringify(line)}\n`).join(''));
  });

  test('a program with questions', async () => {
    const { code, sent } = await start(LOCKS, [{ action: 'run', source: olympus('SONG a; OFFER(a); ECHO(a + "é🔥"); OFFER(a); ECHO(a);') }, 'Zoë\n"', '2']);
    equal([code, sent.slice(1)], [0, [
      { type: 'offer', saved: {} }, { type: 'echo', text: 'Zoë\n"é🔥' }, { type: 'offer', saved: {} }, { type: 'echo', text: '2' }, { type: 'done', saved: {} }]]);
  });

  test('it ends when nobody is there', async () => {
    const { code, sent } = await start(LOCKS, [{ action: 'run', source: olympus('SONG a; OFFER(a); ECHO(a);') }]);
    equal([code, sent.length], [0, 2]);
    equal((await start(LOCKS, [])).sent, []);
  });

  test('Node says no to everything else', async () => {
    // Also if someone finds a way to run JavaScript in there
    const evil = code => new Promise(resolve => {
      const child = spawn(process.execPath, [...LOCKS, '--input-type=module', '-e', code], { stdio: 'pipe', cwd: MYTH });
      let out = '';
      child.stdout.on('data', part => { out += part; });
      child.stderr.on('data', part => { out += part; });
      child.on('exit', () => resolve(out));
    });
    for (const code of [
      `import fs from 'node:fs'; fs.readFileSync(${JSON.stringify(path.join(ROOT, 'README.md'))}); console.log('BAD')`,
      `import fs from 'node:fs'; fs.writeFileSync('x', ''); console.log('BAD')`,
      `import fs from 'node:fs'; fs.readdirSync('..'); console.log('BAD')`,
      `import { execSync } from 'node:child_process'; execSync('node -v'); console.log('BAD')`,
      `import { Worker } from 'node:worker_threads'; new Worker('1', { eval: true }); console.log('BAD')`
    ]) {
      const out = await evil(code);
      ok(!out.includes('BAD') && out.includes('ERR_ACCESS_DENIED'), out);
    }
  });
});
