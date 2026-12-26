// Compiles or runs one program for a web page, see locked.mjs. The files that
// the program uses are only in memory, and there is a limit to everything.
import { check, compile, format } from './compiler.mjs';
import { MythosError, runMythos } from './runner/mythos.mjs';

const MEMORY = 2 ** 26; // bytes for a program
const MAX_LINES = 10_000;
const MAX_SHOWN = 1_000_000; // characters in all of them together

/** Files that are only in memory, so there is nothing else to reach. */
export class Files {
  static MAX_FILES = 50;
  static MAX_SIZE = 1_000_000; // bytes, for all files together
  // The names that every computer can save, because the page can download them
  static PART = /^(?!(con|prn|aux|nul|com\d|lpt\d)(\.|$))[\p{L}\p{N}_-]([\p{L}\p{N}_ .()-]{0,58}[\p{L}\p{N}_()-])?$/iu;

  constructor(files = {}) {
    this.files = new Map();
    this.size = 0;
    for (const [name, text] of Object.entries(files)) this.write(name, text);
    this.before = new Map(this.files);
  }

  /** Checks a name, and gives it without a / at the end. */
  name(text) {
    const name = text.replace(/\/$/, '');
    const parts = name.split('/');
    if (parts.length > 5 || !parts.every(part => Files.PART.test(part))) {
      throw new Error(`"${text.slice(0, 200)}" can't be used here. Use a plain name, like "notes.txt"`);
    }
    return name;
  }

  isFolder(name) {
    return [...this.files.keys()].some(file => file.startsWith(`${name}/`));
  }

  read(text) {
    const name = this.name(text);
    if (this.isFolder(name)) throw new Error(`"${text}" can't be read: it is a folder`);
    if (!this.files.has(name)) throw new Error(`There is no file or folder "${text}"`);
    return this.files.get(name);
  }

  write(text, content, before = '') {
    const name = this.name(text);
    if (this.isFolder(name)) throw new Error(`"${text}" can't be written: it is a folder`);
    if ([...this.files.keys()].some(file => name.startsWith(`${file}/`))) {
      throw new Error(`"${text}" can't be written: a part of it is not a folder`);
    }
    const old = this.files.get(name);
    const size = this.size - Buffer.byteLength(old ?? '') + Buffer.byteLength(before) + Buffer.byteLength(content);
    if (size > Files.MAX_SIZE || (old === undefined && this.files.size >= Files.MAX_FILES)) {
      throw new Error(`There is only room for ${Files.MAX_FILES} files here, and ` +
        `${Files.MAX_SIZE.toLocaleString('en')} bytes in all of them together`);
    }
    this.size = size;
    this.files.set(name, before + content);
  }

  append(text, content) {
    this.write(text, content, this.files.get(this.name(text)));
  }

  exists(text) {
    const name = this.name(text);
    return this.files.has(name) || this.isFolder(name);
  }

  remove(text) {
    const name = this.name(text);
    if (this.isFolder(name)) throw new Error(`"${text}" is a folder, and only files can be removed`);
    this.size -= Buffer.byteLength(this.read(text));
    this.files.delete(name);
  }

  list(text) {
    const folder = text === '' || text === '.' ? '' : `${this.name(text)}/`;
    if (folder && !this.isFolder(folder.slice(0, -1))) throw new Error(`There is no folder "${text}"`);
    const inside = [...this.files.keys()].filter(name => name.startsWith(folder)).map(name => name.slice(folder.length));
    return [...new Set(inside.map(name => name.replace(/\/.*/s, '/')))].sort();
  }

  /** What changed since the last time. */
  changes() {
    const changed = [...this.files].filter(([name, text]) => this.before.get(name) !== text);
    const gone = [...this.before.keys()].filter(name => !this.files.has(name)).map(name => [name, null]);
    this.before = new Map(this.files);
    return Object.fromEntries([...changed, ...gone]);
  }
}

const MAX_SLEEP = 5_000; // milliseconds

const noInternet = () => {
  throw new Error('std.http is turned off here. It works with the myth command on your own computer');
};
const two = number => String(number).padStart(2, '0');

/** What a program can ask for here. */
export const quests = files => ({
  'std.files.read': name => files.read(name),
  'std.files.write': (name, text) => files.write(name, text),
  'std.files.append': (name, text) => files.append(name, text),
  'std.files.exists': name => files.exists(name),
  'std.files.remove': name => files.remove(name),
  'std.files.list': name => files.list(name),

  'std.os.name': () => ({ win32: 'windows', darwin: 'macos' })[process.platform] || 'linux',
  'std.os.folder': () => '/',
  'std.os.variable': () => {
    throw new Error("The settings of this computer can't be read here");
  },

  'std.time.now': () => {
    const now = new Date();
    return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())} ` +
      `${two(now.getHours())}:${two(now.getMinutes())}:${two(now.getSeconds())}`;
  },
  'std.time.clock': () => Date.now(),
  'std.time.sleep': milliseconds => {
    if (milliseconds > MAX_SLEEP) throw new Error(`A program can sleep for ${MAX_SLEEP} milliseconds at most here`);
    if (milliseconds > 0) Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, Number(milliseconds));
  },

  'std.http.get': noInternet,
  'std.http.post': noInternet,
  'std.http.status': noInternet
});

/** Runs a program with these files. `send` gets what it does, and `ask` gives
 * what someone typed. */
export function play(result, saved, { send, ask }) {
  let files, lines = 0, shown = 0;
  const changes = () => ({ saved: files ? files.changes() : {} });
  try {
    files = new Files(saved);
    const allowed = quests(files);
    runMythos(result.wasm, {
      echo: text => {
        lines += 1;
        shown += text.length;
        if (lines > MAX_LINES) throw new MythosError(`Stopped after ${MAX_LINES.toLocaleString('en')} lines. Does a loop never end?`);
        if (shown > MAX_SHOWN) throw new MythosError(`Stopped, because this shows more than ${MAX_SHOWN.toLocaleString('en')} characters`);
        send({ type: 'echo', text });
      },
      offer: () => {
        send({ type: 'offer', ...changes() });
        return ask();
      },
      call: (name, values) => {
        if (!Object.hasOwn(allowed, name)) throw new Error(`${name} doesn't work here`);
        return allowed[name](...values);
      }
    });
    send({ type: 'done', ...changes() });
  } catch (error) {
    const { message, file = 0, line = 0, char_line = 0 } = error;
    send({ type: 'failed', message, file: line ? result.files[file] : null, line, char_line, ...changes() });
  }
}

/** The answer to one request, as the page wants it. */
export function answer({ action, name = 'main', source = '', files = {}, saved = {} }, outside) {
  const { send } = outside;
  const say = ({ errors, warnings = [] }, data) => send({ success: !errors.length, errors, warnings, data });
  try {
    if (action === 'format') {
      const { text, errors } = format(source, name);
      return say({ errors }, { formatted: text });
    }
    if (action === 'check') return say(check(source, name, files), null);
    const result = compile(source, name, files, MEMORY);
    const { errors, wasm, wat, steps, tokens } = result;
    const isRun = action === 'run';
    say(result, {
      files: result.files, // what an error while running says by number
      steps,
      lexical: tokens,
      syntax: !errors.some(({ code }) => code === 'lexical' || code === 'syntax'),
      wat,
      ...(isRun ? {} : { wasm: wasm && Buffer.from(wasm).toString('base64') })
    });
    return isRun && wasm && play(result, saved, outside);
  } catch (error) {
    return say({ errors: [{ code: 'request', file: name, line: 0, char_line: 0, message: error.message }] }, null);
  }
}
