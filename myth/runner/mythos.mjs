// Runs a compiled Mythos program. A module can only do sums and use its own
// memory, so everything that reaches the outside world is passed in from here.

const TOO_DEEP = 'Too many QUESTs are waiting for each other. Does one call itself forever?';

const FAILURES = {
  1: () => "Can't divide by zero",
  2: value => `There is no item ${value} here. Counting starts at 0`,
  3: () => 'This CHEST is NONE, so it has no fields to use',
  4: value => `An array can't have a size of ${value}`,
  5: () => 'The program ran out of memory',
  6: () => 'GOLD can\'t be raised to a negative power. Use SILVER instead',
  7: value => `Expected a GOLD number but got "${value}"`,
  8: value => `Expected a SILVER number but got "${value}"`,
  9: value => `Expected BLESSED or CURSED but got "${value}"`,
  10: () => 'DAY is too small, so this CHRONO would never end',
  11: value => `${value} is too big for GOLD`,
  12: () =>
    'This answer is too big for GOLD, which goes from -9223372036854775808 to ' +
    '9223372036854775807. Use SILVER for bigger numbers',
  13: () => 'This answer is too big for SILVER',
  14: () => 'This has no answer, like a root of a number below zero',
  15: () => TOO_DEEP,
  16: () => 'This is used before its declaration, so there is no QUEST in it yet',
  17: why => why
};

/** The biggest text that can leave a program at once, or come in. */
export const MAX_TEXT = 2 ** 25;
/** More than this of a text doesn't help in a message. */
const MAX_SHOWN = 200;

/**
 * Something the program did wrong while running. Line 0 means unknown. File 0
 * is the main one, the others are in the order that the compiler gives them.
 */
export class MythosError extends Error {
  constructor(message, line = 0, charLine = 0, file = 0) {
    super(message);
    this.line = line;
    this.char_line = charLine;
    this.file = file;
  }
}

/** The number of the file is in the bits above the line, see codegen.rs */
const errorAt = (message, line, col) => new MythosError(message, line & 0xfffff, col, line >>> 20);

const isTooDeep = error => error instanceof RangeError && /call stack/.test(error.message);

/** The luck of std.random. All the other libraries need no JavaScript. */
const RANDOM = {
  number: (low, high) => {
    if (low > high) throw new Error(`There is no number from ${low} to ${high}`);
    // Enough luck for every GOLD, 32 bits at a time
    let luck = 0n;
    for (let i = 0; i < 4; i++) luck = (luck << 32n) | BigInt(Math.floor(Math.random() * 2 ** 32));
    return low + (luck % (high - low + 1n));
  },
  chance: Math.random
};

/**
 * @param {Uint8Array} wasm the compiled program
 * @param {(line: string) => void} echo called for every ECHO
 * @param {() => string} offer called for every OFFER
 * @param {(name: string, values: Array) => any} call does everything else that
 *   needs the computer, like "std.files.read". What it throws ends the program
 */
export function runMythos(wasm, { echo, offer, call }) {
  let exports;

  const read = song => {
    const { buffer } = exports.memory;
    const size = new DataView(buffer).getUint32(song, true);
    if (size > MAX_TEXT) throw new Error(`This text is too long to use here, it has ${size.toLocaleString('en')} bytes`);
    return new TextDecoder('utf-8', { ignoreBOM: true }).decode(new Uint8Array(buffer, song + 4, size));
  };

  const write = text => {
    const bytes = new TextEncoder().encode(text);
    const song = exports.alloc(bytes.length + 4);
    // Look at the memory after alloc: growing it replaces the buffer.
    const { buffer } = exports.memory;
    new DataView(buffer).setUint32(song, bytes.length, true);
    new Uint8Array(buffer, song + 4, bytes.length).set(bytes);
    return song;
  };

  // An array has 8 bytes in front of its items, see runtime.txt
  const writeAll = texts => {
    if (!texts.length) return 0;
    const array = exports.array(BigInt(texts.length), 4, 0, 0);
    exports.hasAddresses(array);
    texts.forEach((text, i) => {
      const song = write(text);
      new DataView(exports.memory.buffer).setUint32(array + 8 + i * 4, song, true);
    });
    return array;
  };

  // Between a value in the program and one in JavaScript, for each type
  const fromProgram = { SONG: read, GOLD: number => number, SILVER: number => number, FATE: Boolean };
  const toProgram = { SONG: write, 'SONG[]': writeAll, GOLD: BigInt, SILVER: Number, FATE: Number };

  /** A QUEST without a block. Its name is like "read(SONG) SONG". */
  const hosted = (file, name) => {
    const [, quest, types, reward] = name.match(/^(\w+)\((.*)\)(?: (.+))?$/);
    const takes = types ? types.split(', ') : [];
    const work = file === 'std.random' ? RANDOM[quest] : (...values) => call(`${file}.${quest}`, values);
    return (...values) => {
      const [line, col] = values.splice(takes.length);
      try {
        const answer = work(...takes.map((type, i) => fromProgram[type](values[i])));
        return reward && toProgram[reward](answer);
      } catch (error) {
        throw isTooDeep(error) ? error : errorAt(error.message, line, col);
      }
    };
  };

  const short = text => (text.length > MAX_SHOWN ? `${text.slice(0, MAX_SHOWN)}...` : text);
  const imports = {
    mythos: {
      echo: song => echo(read(song)),
      offer: () => write(offer()),
      pow: Math.pow,
      fail: (code, line, col, song) => {
        throw errorAt(FAILURES[code](code === 17 ? read(song) : short(read(song))), line, col);
      }
    }
  };
  const module = new WebAssembly.Module(wasm);
  for (const { module: file, name } of WebAssembly.Module.imports(module)) {
    if (file !== 'mythos') imports[file] = { ...imports[file], [name]: hosted(file, name) };
  }

  exports = new WebAssembly.Instance(module, imports).exports;
  try {
    exports.main();
  } catch (error) {
    if (isTooDeep(error)) throw new MythosError(TOO_DEEP);
    throw error;
  }
}
