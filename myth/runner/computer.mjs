// What the libraries in library/std ask of the computer: files, the time and
// other computers. The rest of those libraries is Mythos.
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { MAX_TEXT } from './mythos.mjs';

const MAX_WRITTEN = 2 ** 30; // bytes in one run, so that a loop can't fill the disk
const MAX_ANSWER = 10_000_000; // bytes of another computer
const SECONDS = 30; // to wait for all of it
const TRUST = 'Add --trust if the program may do that';

const WORDS = {
  ENOTDIR: 'a part of it is not a folder',
  EISDIR: 'it is a folder',
  EACCES: 'you are not allowed to',
  EPERM: 'you are not allowed to',
  EBUSY: 'another program is using it',
  ENAMETOOLONG: 'the name is too long',
  ENOSPC: 'the disk is full'
};

/**
 * Lets a program use this computer. Without `trust` that is only the folder it
 * runs in and what is below, because a program can be someone else's.
 */
export class Computer {
  constructor(folder = '.', { trust = false } = {}) {
    this.folder = path.resolve(folder);
    this.trust = trust;
    this.written = 0;
  }

  /** Does "std.files.read" and gives back its REWARD, or a promise of it. */
  call(name, values) {
    // A name can only be one of these, never something else that is in here
    if (!Object.hasOwn(QUESTS, name)) throw new Error(`${name} doesn't work here`);
    return QUESTS[name](this, ...values);
  }

  /** The real place of a file. `follow` also looks where the file points to. */
  place(text, follow = true) {
    if (!text) throw new Error('The name of the file is empty');
    // eslint-disable-next-line no-control-regex
    if (/[\0-\x1f]/.test(text)) throw new Error(`"${text}" is not a name for a file`);
    const wanted = path.resolve(this.folder, text);
    if (this.trust) return wanted;

    const refuse = () => {
      throw new Error(`"${text}" is not in this folder. ${TRUST}`);
    };
    // Windows has names with a meaning, like NUL, C:x and //server
    if (path.sep === '\\' && /:|^[\\/]{2}|(^|[\\/])(con|prn|aux|nul|com\d|lpt\d|conin\$|conout\$)[ .]*(\.|[\\/]|$)/i.test(
      text.replace(/^[a-z]:[\\/]/i, ''))) refuse();
    const home = fs.realpathSync.native(this.folder);
    if (!isBelow(this.folder, wanted) && !isBelow(home, wanted)) refuse();
    // A link can point to somewhere else, so look where it really is
    let real = follow || wanted === this.folder ? wanted : path.dirname(wanted);
    const rest = follow || wanted === this.folder ? [] : [path.basename(wanted)];
    for (;;) {
      try {
        real = fs.realpathSync.native(real);
        break;
      } catch (error) {
        if (error.code !== 'ENOENT' && error.code !== 'ENOTDIR') refuse();
        // A link to a place that isn't there yet is one too
        if (isLink(real) || path.dirname(real) === real) refuse();
        rest.unshift(path.basename(real));
        real = path.dirname(real);
      }
    }
    const found = path.join(real, ...rest);
    if (!isBelow(home, found)) refuse();
    const names = path.relative(home, found).split(path.sep);
    if (names.some(name => name.startsWith('.'))) {
      throw new Error(`"${text}" starts with a dot, and those files often have secrets. ${TRUST}`);
    }
    if (PRIVATE.some(folder => isBelow(folder, found) && !isBelow(folder, home))) refuse();
    return found;
  }
}

const isBelow = (folder, file) => {
  const way = path.relative(folder, file);
  return way !== '..' && !way.startsWith(`..${path.sep}`) && !path.isAbsolute(way);
};

const isLink = file => {
  try {
    return fs.lstatSync(file).isSymbolicLink();
  } catch {
    return false;
  }
};

/** Where other programs keep passwords and such, for who runs one at home. */
const PRIVATE = ['AppData', 'Library'].map(name => path.join(os.homedir(), name));

/** Says what is wrong with a file in plain words. */
function trouble(name, action, work) {
  try {
    return work();
  } catch (error) {
    if (!error.code) throw error;
    if (error.code === 'ENOENT') throw new Error(`There is no file or folder "${name}"`);
    if (error.code === 'ERR_ENCODING_INVALID_ENCODED_DATA') throw new Error(`"${name}" is not a text file`);
    throw new Error(`"${name}" can't be ${action}: ${WORDS[error.code] || error.message}`);
  }
}

function read(name, file) {
  const about = fs.statSync(file);
  if (about.isDirectory()) throw new Error(`"${name}" can't be read: it is a folder`);
  if (!about.isFile()) throw new Error(`"${name}" can't be read: it is not a file`);
  if (about.size > MAX_TEXT) throw new Error(`"${name}" is too big to read, it has ${about.size.toLocaleString('en')} bytes`);
  // Windows has two characters at the end of a line, and some programs put a
  // mark for UTF-8 in front, which this leaves out
  return new TextDecoder('utf-8', { fatal: true }).decode(fs.readFileSync(file)).replace(/\r\n?/g, '\n');
}

function write(computer, name, text, flag) {
  const file = computer.place(name);
  computer.written += Buffer.byteLength(text);
  if (computer.written > MAX_WRITTEN && !computer.trust) {
    throw new Error(`This program has written ${MAX_WRITTEN.toLocaleString('en')} bytes, which is a lot. ${TRUST}`);
  }
  trouble(name, 'written', () => {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, text, { flag });
  });
}

function list(computer, name) {
  const items = fs.readdirSync(computer.place(name || '.'), { withFileTypes: true });
  return items.filter(item => computer.trust || !item.name.startsWith('.'))
    .map(item => item.name + (item.isDirectory() ? '/' : '')).sort();
}

const two = number => String(number).padStart(2, '0');

function now() {
  const time = new Date();
  const [year, ...rest] = [time.getFullYear(), time.getMonth() + 1, time.getDate(), time.getHours(), time.getMinutes(), time.getSeconds()];
  const [month, day, hour, minute, second] = rest.map(two);
  return `${year}-${month}-${day} ${hour}:${minute}:${second}`;
}

async function sleep(milliseconds) {
  for (let left = Number(milliseconds); left > 0; left -= 2 ** 30) {
    await new Promise(resolve => setTimeout(resolve, Math.min(left, 2 ** 30)));
  }
}

/** The status and the text of an answer. The status is 0 when there is none. */
async function http(address, text) {
  if (!/^https?:\/\//i.test(address)) {
    throw new Error(`An address starts with https:// or http://, but this is "${address}"`);
  }
  if (!URL.canParse(address)) throw new Error(`"${address}" is not a good address`);
  const headers = { 'User-Agent': 'Mythos' };
  if (text !== undefined) {
    headers['Content-Type'] = /^\s*[{[]/.test(text) ? 'application/json' : 'text/plain; charset=utf-8';
  }
  try {
    const signal = AbortSignal.timeout(SECONDS * 1000);
    const answer = await fetch(address, { method: text === undefined ? 'GET' : 'POST', body: text, headers, signal });
    const parts = [];
    let size = 0;
    for await (const part of answer.body || []) {
      size += part.length;
      if (size > MAX_ANSWER) return { status: answer.status, isBig: true };
      parts.push(part);
    }
    const [, charset = 'utf-8'] = /charset="?([\w-]+)/i.exec(answer.headers.get('Content-Type')) || [];
    return { status: answer.status, why: answer.statusText, text: decode(Buffer.concat(parts), charset) };
  } catch (error) {
    const { name, code, message } = error.cause || error;
    return { status: 0, why: name === 'TimeoutError' ? `none in ${SECONDS} seconds` : code || message };
  }
}

function decode(bytes, charset) {
  try {
    return new TextDecoder(charset).decode(bytes);
  } catch {
    return new TextDecoder().decode(bytes);
  }
}

async function fetchText(address, sent) {
  const { status, why, text, isBig } = await http(address, sent);
  if (!status) throw new Error(`No answer from ${address} (${why})`);
  if (status >= 400) throw new Error(`${address} answered with error ${status}${why ? `, ${why}` : ''}`);
  if (isBig) throw new Error(`The answer of ${address} is too big`);
  return text;
}

/** All that a program can ask for. Whole numbers come as a BigInt. */
export const QUESTS = {
  'std.files.read': (computer, name) => {
    const file = computer.place(name);
    return trouble(name, 'read', () => read(name, file));
  },
  'std.files.write': (computer, name, text) => write(computer, name, text, 'w'),
  'std.files.append': (computer, name, text) => write(computer, name, text, 'a'),
  'std.files.exists': (computer, name) => fs.existsSync(computer.place(name)),
  'std.files.remove': (computer, name) => {
    const file = computer.place(name, false);
    trouble(name, 'removed', () => {
      if (fs.lstatSync(file).isDirectory()) throw new Error(`"${name}" is a folder, and only files can be removed`);
      fs.unlinkSync(file);
    });
  },
  'std.files.list': (computer, name) => trouble(name, 'listed', () => list(computer, name)),

  'std.os.name': () => ({ win32: 'windows', darwin: 'macos' })[process.platform] || 'linux',
  'std.os.folder': computer => computer.folder,
  'std.os.variable': (computer, name) => {
    if (!computer.trust) throw new Error(`The settings of this computer can have secrets in them. ${TRUST}`);
    return process.env[name] || '';
  },

  'std.time.now': now,
  'std.time.clock': () => Date.now(),
  'std.time.sleep': (computer, milliseconds) => sleep(milliseconds),

  'std.http.get': (computer, address) => fetchText(address),
  'std.http.post': (computer, address, text) => fetchText(address, text),
  'std.http.status': async (computer, address) => (await http(address)).status
};
