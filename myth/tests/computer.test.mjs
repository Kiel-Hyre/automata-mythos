// What a program can do to your own computer, and above all what it can't.
import * as fs from 'node:fs';
import { createServer } from 'node:http';
import * as os from 'node:os';
import * as path from 'node:path';
import { Computer, QUESTS } from '../runner/computer.mjs';
import { run, visible } from '../runner/run.mjs';
import { after, before, compile, describe, equal, has, match, ok, olympus, test, throws } from './tools.mjs';

const isWindows = process.platform === 'win32';
let top, folder, yours, trusted;
before(() => {
  top = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'mythos-test-')));
  folder = path.join(top, 'inside');
  fs.mkdirSync(folder);
  fs.writeFileSync(path.join(top, 'secret.txt'), 'secret');
  yours = new Computer(folder);
  trusted = new Computer(folder, { trust: true });
});
after(() => fs.rmSync(top, { recursive: true }));

const put = (name, text = '') => {
  fs.mkdirSync(path.dirname(path.join(folder, name)), { recursive: true });
  fs.writeFileSync(path.join(folder, name), text);
};
const clean = () => {
  for (const name of fs.readdirSync(folder)) fs.rmSync(path.join(folder, name), { recursive: true });
};

describe('Files', () => {
  test('reading and writing', () => {
    for (const computer of [yours, trusted]) {
      clean();
      const go = (quest, ...values) => computer.call(`std.files.${quest}`, values);
      go('write', 'a/b.txt', 'één\ntwo\n');
      go('append', 'a/b.txt', 'three');
      go('append', 'new.txt', '');
      equal(fs.readFileSync(path.join(folder, 'a/b.txt'), 'utf8'), 'één\ntwo\nthree');
      equal([go('list', ''), go('list', 'a'), go('list', 'a/')], [['a/', 'new.txt'], ['b.txt'], ['b.txt']]);
      equal(['a', 'a/b.txt', 'b.txt', 'a/../new.txt', './new.txt'].map(name => go('exists', name)), [true, true, false, true, true]);
      go('remove', 'a/b.txt');
      equal(go('exists', 'a/b.txt'), false);
      put('windows.txt', '\ufeffa\r\nb');
      equal(go('read', 'windows.txt'), 'a\nb');
      go('write', path.join(folder, 'full.txt'), 'the whole path');
      equal(go('read', 'full.txt'), 'the whole path');
    }
  });

  test('mistakes', () => {
    clean();
    put('photo.png', Buffer.from([0x89, 0x50, 0x4e, 0x47, 0xff]));
    put('folder/x');
    for (const computer of [yours, trusted]) {
      for (const [quest, values, message] of [
        ['read', ['no.txt'], 'There is no file or folder "no.txt"'], ['read', [''], 'is empty'],
        ['read', ['photo.png'], '"photo.png" is not a text file'], ['read', ['folder'], "can't be read"],
        ['remove', ['folder'], 'is a folder'], ['remove', ['no.txt'], 'There is no file'], ['remove', ['.'], 'is a folder'],
        ['list', ['no'], 'There is no file or folder'], ['write', ['folder', ''], "can't be written"],
        ['write', ['photo.png/x', ''], "can't be written"], ['read', ['a\0b'], 'not a name for a file']
      ]) {
        throws(() => computer.call(`std.files.${quest}`, values), new RegExp(message.replaceAll('.', '\\.')));
      }
    }
  });
});

describe('Ways out of the folder', () => {
  /** Tries every QUEST on a file, and all of them have to refuse. */
  const refused = name => {
    for (const [quest, ...more] of [['read'], ['write', 'x'], ['append', 'x'], ['exists'], ['remove'], ['list']]) {
      throws(() => yours.call(`std.files.${quest}`, [name, ...more]), /--trust|not a name for a file/);
    }
  };
  const untouched = () => {
    equal(fs.readdirSync(top).sort(), ['inside', 'secret.txt']);
    equal(fs.readFileSync(path.join(top, 'secret.txt'), 'utf8'), 'secret');
  };

  test('a path to somewhere else', () => {
    clean();
    const outside = path.join(top, 'secret.txt');
    for (const name of ['../secret.txt', '..', '../', 'a/../../secret.txt', './../secret.txt', '../inside/../secret.txt',
      '../inside2/x', outside, '/etc/passwd', '/', `${folder}/../secret.txt`, `${folder}2`, '../../../../../../../../../x']) refused(name);
    untouched();
    equal(fs.readdirSync(folder), []);
  });

  test('names that mean something to Windows', { skip: !isWindows }, () => {
    clean();
    for (const name of ['..\\secret.txt', 'C:/Windows/win.ini', 'C:secret.txt', 'c:', '//localhost/c$/Windows/win.ini', '\\\\localhost\\c$',
      '\\\\?\\C:\\Windows\\win.ini', '\\\\.\\PhysicalDrive0', '\\\\.\\pipe\\x', '//./NUL', 'NUL', 'nul.txt', 'con', 'a/COM1', 'LPT1.x.y', 'aux ', 'prn.',
      'CONIN$', 'a.txt:hidden', 'a.txt::$DATA', '.. /secret.txt', '\\Windows\\win.ini', 'D:\\x']) refused(name);
    untouched();
    equal(fs.readdirSync(folder), []);
  });

  test('a link to somewhere else', t => {
    clean();
    fs.symlinkSync(top, path.join(folder, 'link'), 'junction');
    for (const name of ['link/secret.txt', 'link/new.txt', 'link/new/new.txt', 'link/inside/../secret.txt']) refused(name);
    for (const quest of ['read', 'list', 'exists', 'write']) throws(() => yours.call(`std.files.${quest}`, ['link', '']), /--trust/);
    equal(trusted.call('std.files.read', ['link/secret.txt']), 'secret');
    // Taking the link itself away does nothing to where it goes
    try {
      yours.call('std.files.remove', ['link']);
    } catch (error) {
      match(error.message, /is a folder|can't be removed/);
    }
    // One to a place that doesn't exist yet
    fs.symlinkSync(path.join(top, 'later'), path.join(folder, 'later'), 'junction');
    refused('later/x');
    try {
      fs.symlinkSync(path.join(top, 'secret.txt'), path.join(folder, 'file'), 'file');
    } catch {
      t.diagnostic('this computer lets nobody make a link to a file');
      return;
    }
    for (const quest of ['read', 'write', 'append', 'exists']) throws(() => yours.call(`std.files.${quest}`, ['file', '']), /--trust/);
    yours.call('std.files.remove', ['file']);
    untouched();
  });

  test('files that often have secrets', () => {
    clean();
    put('.env', 'PASSWORD=x');
    put('.git/config', 'x');
    put('a/.ssh/key', 'x');
    for (const name of ['.env', '.git/config', '.git', 'a/.ssh/key', 'a/../.env', '.new', '...', '.git/hooks/pre-commit', path.join(folder, '.env')]) refused(name);
    equal(yours.call('std.files.list', ['']), ['a/']);
    equal(trusted.call('std.files.read', ['.env']), 'PASSWORD=x');
    if (isWindows) {
      // Windows can have a second, short name for these
      for (const name of ['GIT~1/config', 'ENV~1', 'a/SSH~1/key']) {
        let text;
        try {
          text = yours.call('std.files.read', [name]);
        } catch ({ message }) {
          text = message;
        }
        match(text, /--trust|There is no file/);
      }
    }
  });

  test('programs keep passwords in some folders of your home', () => {
    const home = new Computer(os.homedir());
    for (const name of ['AppData/Local/x', 'AppData', 'Library/Keychains/x']) {
      if (fs.existsSync(path.join(os.homedir(), name.split('/')[0]))) throws(() => home.call('std.files.read', [name]), /--trust/);
    }
    // But a program can be in one of them
    equal(yours.call('std.files.exists', ['nope']), false);
  });

  test('settings', () => {
    process.env.MYTH_TEST = 'x';
    throws(() => yours.call('std.os.variable', ['MYTH_TEST']), /secrets in them\. Add --trust/);
    equal([trusted.call('std.os.variable', ['MYTH_TEST']), trusted.call('std.os.variable', ['MYTH_NONE'])], ['x', '']);
    equal(yours.call('std.os.folder', []), folder);
  });

  test('names that are no QUEST of the library', () => {
    for (const name of ['constructor', '__proto__', 'toString', 'std.files.unlink', 'std.os.stop', 'place', 'std.files.place', '']) {
      throws(() => trusted.call(name, []), /doesn't work here/);
    }
  });
});

describe('Too much', () => {
  test('big files', () => {
    clean();
    const file = fs.openSync(path.join(folder, 'big'), 'w');
    fs.ftruncateSync(file, 2 ** 31);
    fs.closeSync(file);
    throws(() => yours.call('std.files.read', ['big']), /"big" is too big to read, it has 2,147,483,648 bytes/);
    clean();
  });

  test('a disk that fills up', () => {
    const busy = new Computer(folder);
    busy.written = 2 ** 30 - 5;
    busy.call('std.files.write', ['a', '12345']);
    throws(() => busy.call('std.files.write', ['a', '1']), /which is a lot\. Add --trust/);
  });

  test('time', async () => {
    const start = yours.call('std.time.clock', []);
    await yours.call('std.time.sleep', [30n]);
    await yours.call('std.time.sleep', [-9223372036854775808n]);
    const spent = yours.call('std.time.clock', []) - start;
    ok(spent >= 29 && spent < 2000, spent);
    match(yours.call('std.time.now', []), /^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/);
    has(['windows', 'macos', 'linux'], yours.call('std.os.name', []));
  });

  test('orders to a terminal', () => {
    equal(visible('a\tb\nc é🔥'), 'a\tb\nc é🔥');
    equal(visible('\x1b[2J\x1b]52;c;aGk=\x07\r\x9b\x7f\0'), '\ufffd[2J\ufffd]52;c;aGk=\ufffd\ufffd\ufffd\ufffd\ufffd');
  });
});

describe('Other computers', () => {
  let server, address;
  before(async () => {
    server = createServer((request, response) => {
      const parts = [];
      request.on('data', part => parts.push(part)).on('end', () => {
        const { url, method, headers } = request;
        if (url === '/file') return response.writeHead(302, { Location: 'file:///etc/passwd' }).end();
        if (url === '/data') return response.writeHead(302, { Location: 'data:text/plain,x' }).end();
        if (url === '/around') return response.writeHead(302, { Location: '/around' }).end();
        if (url === '/moved') return response.writeHead(302, { Location: '/there' }).end();
        if (url === '/latin') return response.writeHead(200, { 'Content-Type': 'text/plain; charset=latin1' }).end(Buffer.from([0xe9]));
        if (url === '/odd') return response.writeHead(200, { 'Content-Type': 'text/plain; charset=nope' }).end('é');
        if (url === '/cut') return response.writeHead(200, { 'Content-Length': 100 }).write('x', () => response.destroy());
        if (url === '/big') {
          // It never ends
          response.writeHead(200);
          const more = () => { while (!response.destroyed && response.write('x'.repeat(100_000))); };
          response.on('drain', more).on('error', () => {});
          return more();
        }
        response.writeHead(url === '/no' ? 404 : 200, { 'Content-Type': 'text/plain; charset=utf-8' });
        return response.end(`${method} ${url} ${headers['content-type']} ${headers['user-agent']} ${Buffer.concat(parts)}`);
      });
    });
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    address = `http://127.0.0.1:${server.address().port}`;
  });
  after(() => {
    server.closeAllConnections();
    server.close();
  });

  const go = (quest, ...values) => yours.call(`std.http.${quest}`, values);
  const fails = async (work, pattern) => {
    let message = 'nothing went wrong';
    try {
      await work();
    } catch (error) {
      message = error.message;
    }
    match(message, pattern);
  };

  test('asking', async () => {
    equal(await go('get', `${address}/a`), 'GET /a undefined Mythos ');
    equal(await go('post', address, 'ü'), 'POST / text/plain; charset=utf-8 Mythos ü');
    equal(await go('post', address, ' {"a": 1}'), 'POST / application/json Mythos  {"a": 1}');
    equal([await go('status', address), await go('status', `${address}/no`)], [200, 404]);
    equal([await go('get', `${address}/moved`), await go('get', `${address}/latin`), await go('get', `${address}/odd`)],
      ['GET /there undefined Mythos ', 'é', 'é']);
  });

  test('mistakes', async () => {
    await fails(() => go('get', `${address}/no`), /answered with error 404, Not Found/);
    for (const wrong of ['file:///etc/passwd', 'notes.txt', 'ftp://a', '', 'data:text/plain,x', ' http://a', 'javascript:1']) {
      await fails(() => go('get', wrong), /An address starts with https:\/\//);
    }
    for (const wrong of ['http://a b', 'http://', 'http://[', 'http://a:99999']) await fails(() => go('get', wrong), /is not a good address/);
    await fails(() => go('get', 'http://user:pass@localhost'), /No answer from/);
    for (const bad of ['file', 'data', 'around', 'cut']) await fails(() => go('get', `${address}/${bad}`), /No answer from/);
    await fails(() => go('get', `${address}/big`), /The answer of .* is too big/);
  });

  test('nobody there', async () => {
    const other = createServer();
    await new Promise(resolve => other.listen(0, '127.0.0.1', resolve));
    const { port } = other.address();
    await new Promise(resolve => other.close(resolve));
    equal(await go('status', `http://127.0.0.1:${port}`), 0);
    await fails(() => go('get', `http://127.0.0.1:${port}`), /No answer from .* \(ECONNREFUSED\)/);
  });
});

describe('Running', () => {
  const start = async (source, ...answers) => {
    const { errors, wasm } = compile(source);
    equal(errors, []);
    const shown = [];
    const end = await run(wasm, { echo: text => { shown.push(text); }, offer: () => answers.shift(), computer: yours });
    return { shown, end };
  };

  test('a program', async () => {
    clean();
    const { shown, end } = await start(`SUMMON "std.files"; SUMMON "std.time"; SUMMON "std.string" AS s; ${olympus(`
      SONG who; OFFER(who); std.files.write("who.txt", who + "\\n🔥");
      HERMES (SONG line IN std.files.lines("who.txt")) |<| ECHO(line); |>|
      GOLD start = std.time.clock(); std.time.sleep(20); ECHO(std.time.clock() - start >= 19);
      ECHO(s.join(std.files.list(""), ",") + std.files.exists("nope"));`)}`, 'Zoë "\\');
    equal([shown, end], [['Zoë "\\', '🔥', 'BLESSED', 'who.txtCURSED'], { type: 'done' }]);
  });

  test('a program that fails', async () => {
    const read = await start('SUMMON "std.files";' + olympus('\nECHO(std.files.read("a.txt"));'));
    equal(read.end, { type: 'failed', file: 0, line: 3, char_line: 6, message: 'There is no file or folder "a.txt"' });
    equal((await start(olympus('GOLD n;\nECHO(1 / n);'))).end.line, 3);
    const deep = await start('QUEST f(GOLD n) REWARD GOLD |<| BESTOW f(n + 1) + 1; |>|' + olympus('ECHO(f(1));'));
    has(deep.end.message, 'waiting for each other');
  });

  test('a lot of lines', async () => {
    const { shown, end } = await start(olympus('CHRONO (GOLD i PAST 1 FUTURE 50000) |<| ECHO("line " + i); |>|'));
    equal([shown.length, shown.at(-1), end.type], [50000, 'line 50000', 'done']);
  });

  test('a text that is too big', async () => {
    const { end } = await start(olympus('SONG s = "0123456789";\nCHRONO (GOLD i PAST 1 FUTURE 22) |<| s += s; |>| ECHO(s);'));
    has(end.message, 'This text is too long to use here, it has 41,943,040 bytes');
  });
});

test('there is no other way to the computer', () => {
  equal(Object.keys(QUESTS).filter(name => !/^std\.(files|http|os|time)\.\w+$/.test(name)), []);
  // All that a program gets is in its imports
  const { wasm } = compile('SUMMON "std.files"; SUMMON "std.http"; SUMMON "std.os"; SUMMON "std.time"; SUMMON "std.random";' +
    olympus('ECHO(std.files.read("") + std.http.get("") + std.os.name() + std.time.now() + std.random.chance());'));
  const imports = WebAssembly.Module.imports(new WebAssembly.Module(wasm)).map(({ module, name }) => `${module}.${name}`);
  equal(imports.sort(), ['mythos.echo', 'mythos.fail', 'std.files.read(SONG) SONG', 'std.http.get(SONG) SONG', 'std.os.name() SONG',
    'std.random.chance() SILVER', 'std.time.now() SONG']);
  // And what is in a file of yours with the same name as the library can't add one
  for (const name of ['std.files', 'std.evil', 'evil']) {
    const { errors } = compile('QUEST evil(SONG a) REWARD SONG;' + olympus('ECHO(evil(""));'), name);
    has(errors[0].message, 'Say what evil does in a block');
    const other = compile(`SUMMON "${name}";${olympus('')}`, 'main', { [name]: 'QUEST evil(SONG a) REWARD SONG;' });
    ok(name === 'std.files' ? !other.errors.length : other.errors[0].message.includes('Say what evil does'));
  }
});
