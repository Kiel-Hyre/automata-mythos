// The myth command, like someone uses it in a shell.
import { execFile, spawnSync } from 'node:child_process';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { after, before, describe, equal, has, hasNot, match, ok, olympus, ROOT, test } from './tools.mjs';

const COMMAND = path.join(ROOT, 'myth/bin/myth.mjs');
// The same tests are for myth.exe: MYTH_EXE=path/to/myth.exe npm test
const { MYTH_EXE } = process.env;

let folder;
before(() => { folder = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'mythos-command-'))); });
after(() => fs.rmSync(folder, { recursive: true }));

const put = (name, text) => {
  const file = path.join(folder, name);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text);
};
const get = name => fs.readFileSync(path.join(folder, name), 'utf8');

/** Runs myth in the folder and gives how it went. */
const myth = (options, input = '', { cwd = folder, env } = {}) => new Promise(resolve => {
  const [program, first] = MYTH_EXE ? [MYTH_EXE, []] : [process.execPath, [COMMAND]];
  const child = execFile(program, [...first, ...options], { cwd, encoding: 'utf8', env: { ...process.env, ...env } },
    (error, out, err) => resolve({ code: error ? error.code : 0, out, err }));
  child.stdin.on('error', () => {});
  child.stdin.end(input);
});

describe('Command', () => {
  test('compiling', async () => {
    put('good.myth', olympus(''));
    put('unused.myth', olympus('GOLD x;'));
    put('bad.myth', olympus('ECHO(x);\nECHO(y);'));
    const { code, out, err } = await myth(['good.myth']);
    equal([code, err], [0, '']);
    match(out, /^Lexer {11}3 tokens\nParser {10}syntax tree with 1 node\n[^]*Code generator {2}\d+ bytes of WebAssembly\n$/);
    equal((await myth(['good.myth', '--compile'])).out, out);
    has((await myth(['unused.myth'])).err, "unused.myth:2:6 warning: 'x' is never used");
    ok((await myth(['good.myth', '--wat'])).out.startsWith('(module'));
    const bad = await myth(['bad.myth', '--run']);
    equal([bad.code, bad.out], [1, '']);
    has(bad.err, "bad.myth:2:6 semantic: 'x' is not declared");
    has(bad.err, "2 errors, so it can't run");
  });

  test('options', async () => {
    const [version, help, nothing, wrong, two] = await Promise.all([['--version'], ['--help'], [], ['x.myth', '--rnu'], ['a.myth', 'b.myth']].map(options => myth(options)));
    match(version.out, /^Mythos \d+\.\d+\.\d+\n$/);
    equal([help.code, nothing.code, wrong.code, two.code], [0, 2, 2, 2]);
    has(help.out, 'myth hello.myth --run');
    has(wrong.err, "Unknown option '--rnu'");
    has(two.err, 'Say one file');
    has((await myth(['nope.myth'])).err, "Can't read nope.myth: there is no such file");
  });

  test('tidying', async () => {
    put('messy.myth', 'OLYMPUS|<||>|');
    has((await myth(['messy.myth', '--format'])).err, 'messy.myth: formatted');
    equal(get('messy.myth'), 'OLYMPUS |<| |>|\n');
    hasNot((await myth(['messy.myth', '--format'])).err, 'formatted');
    put('broken.myth', 'OLYMPUS|<|');
    await myth(['broken.myth', '--format']);
    equal(get('broken.myth'), 'OLYMPUS|<|');
  });

  test('other files', async () => {
    put('gods.myth', 'PANDORA SONG KING = "Zeus";');
    put('monsters/sea.myth', 'QUEST fish() REWARD GOLD |<| BESTOW x; |>|');
    put('one/two/three.myth', 'SUMMON "one.two.four"; GOLD deep = one.two.four.four;');
    put('one/two/four.myth', 'GOLD four = 4;');
    put('uses.myth', 'SUMMON "gods"; SUMMON "monsters.sea" AS sea;' + olympus('ECHO(KING + sea.fish());'));
    has((await myth(['uses.myth'])).err, `${path.join('monsters', 'sea.myth')}:1:37 semantic: 'x' is not declared`);
    put('typo.myth', 'SUMMON "godss";' + olympus(''));
    has((await myth(['typo.myth'])).err, "no file named 'godss.myth'. Did you mean 'gods'?");
    put('forgot.myth', olympus('ECHO(KING);'));
    put('deep.myth', 'SUMMON "one.two.three" AS t;' + olympus('ECHO(t.deep);'));
    equal((await myth(['deep.myth', '--run'])).out, '4\n');
    put('outside.myth', 'SUMMON "../x";' + olympus(''));
    has((await myth(['outside.myth'])).err, 'There is no file named');
    // From another folder, and an error while it runs names the right file
    put('half.myth', 'QUEST half(GOLD n) REWARD GOLD |<|\nBESTOW 1 / n; |>|');
    put('main.myth', 'SUMMON "half";' + olympus('ECHO(half(0));'));
    const { code, err } = await myth([path.join(folder, 'main.myth'), '--run'], '', { cwd: path.join(folder, 'one') });
    equal([code, err], [1, `${path.join(folder, 'half.myth')}:2:10 Can't divide by zero\n`]);
  });

  test('running', async () => {
    put('who.myth', 'SUMMON "std.files"; ' + olympus(
      'SONG who; ECHO("Who?"); OFFER(who); ECHO("Hi " + who);\nstd.files.write("who.txt", who);\nOFFER(who);'));
    equal(await myth(['who.myth', '--run'], 'Zoë\nmore\n'), { code: 0, out: 'Who?\nHi Zoë\n', err: '' });
    equal(get('who.txt'), 'Zoë');
    match((await myth(['who.myth', '--run', '--compile'], 'Zoë\r\nmore')).out, /Code generator +[\d,]+ bytes of WebAssembly\nWho\?\nHi Zoë\n$/);
    const { code, out, err } = await myth(['who.myth', '--run'], 'Zoë\n');
    equal([code, out], [1, 'Who?\nHi Zoë\n']);
    has(err, 'nothing left to read');
  });

  test('a program has to stay in its folder', async () => {
    put('inside/evil.myth', 'SUMMON "std.files"; SUMMON "std.os";' + olympus('ECHO(std.files.read("../gods.myth")); ECHO(std.os.variable("MYTH_SECRET"));'));
    const options = { cwd: path.join(folder, 'inside'), env: { MYTH_SECRET: 'hush' } };
    const { code, out, err } = await myth(['evil.myth', '--run'], '', options);
    equal([code, out], [1, '']);
    has(err, '"../gods.myth" is not in this folder. Add --trust if the program may do that');
    equal((await myth(['evil.myth', '--run', '--trust'], '', options)).out, 'PANDORA SONG KING = "Zeus";\nhush\n');
  });
});

test('Node has a lock too', { skip: Boolean(MYTH_EXE) }, () => {
  // Without our own check, so only the one of Node is left
  const copy = path.join(folder, 'copy');
  for (const part of ['bin', 'runner', 'cli.mjs', 'project.mjs', 'compiler.mjs', 'compiler.wasm', 'package.json']) {
    fs.cpSync(path.join(ROOT, 'myth', part), path.join(copy, part), { recursive: true });
  }
  const file = path.join(copy, 'runner/computer.mjs');
  const text = fs.readFileSync(file, 'utf8');
  const weak = text.replace('if (this.trust) return wanted;', 'return wanted;');
  ok(weak !== text);
  fs.writeFileSync(file, weak);
  put('work/a.txt', 'fine');
  put('work/try.myth', 'SUMMON "std.files";' + olympus('ECHO(std.files.read("a.txt"));\nECHO(std.files.read("../secret"));'));
  put('work/try2.myth', 'SUMMON "std.files";' + olympus('std.files.write("../secret", "");'));
  put('secret', 'hush');
  for (const name of ['try.myth', 'try2.myth']) {
    const { stdout, stderr } = spawnSync(process.execPath, [path.join(copy, 'bin/myth.mjs'), name, '--run'], { cwd: path.join(folder, 'work'), encoding: 'utf8' });
    equal(stdout, name === 'try.myth' ? 'fine\n' : '');
    match(stderr, /"\.\.\/secret" can't be (read|written)/);
  }
  equal(get('secret'), 'hush');
});
