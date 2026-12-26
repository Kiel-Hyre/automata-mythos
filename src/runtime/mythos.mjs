// Runs a compiled Mythos program. A module can only do sums and use its own
// memory, so everything that reaches the outside world is passed in from here.

const TOO_DEEP =
  "Too many QUESTs are waiting for each other. Does one call itself forever?";

const FAILURES = {
  1: () => "Can't divide by zero",
  2: value => `There is no item ${value} here. Counting starts at 0`,
  3: () => "This CHEST is NONE, so it has no fields to use",
  4: value => `An array can't have a size of ${value}`,
  5: () => "The program ran out of memory",
  6: () => "GOLD can't be raised to a negative power. Use SILVER instead",
  7: value => `Expected a GOLD number but got "${value}"`,
  8: value => `Expected a SILVER number but got "${value}"`,
  9: value => `Expected BLESSED or CURSED but got "${value}"`,
  10: () => "DAY is too small, so this CHRONO would never end",
  11: value => `${value} is too big for GOLD`,
  12: () =>
    "This answer is too big for GOLD, which goes from -9223372036854775808 to " +
    "9223372036854775807. Use SILVER for bigger numbers",
  13: () => "This answer is too big for SILVER",
  14: () => "This has no answer, like a root of a number below zero",
  15: () => TOO_DEEP,
  16: () =>
    "This is used before its declaration, so there is no QUEST in it yet"
};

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

/** Thrown out of the program when OFFER runs and there is no input left. */
export class InputNeeded extends Error {}

/**
 * @param {Uint8Array} wasm the compiled program
 * @param {(line: string) => void} echo called for every ECHO
 * @param {() => string | null} offer called for every OFFER, null when there
 *   is nothing to read
 */
export async function runMythos(wasm, { echo, offer }) {
  let exports;

  const read = song => {
    const { buffer } = exports.memory;
    const size = new DataView(buffer).getUint32(song, true);
    return new TextDecoder().decode(new Uint8Array(buffer, song + 4, size));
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

  const mythos = {
    echo: song => echo(read(song)),
    offer: () => {
      const text = offer();
      if (text === null) throw new InputNeeded();
      return write(text);
    },
    pow: Math.pow,
    fail: (code, line, col, song) => {
      // The number of the file is in the bits above the line, see codegen.py
      throw new MythosError(
        FAILURES[code](read(song)),
        line & 0xfffff,
        col,
        line >>> 20
      );
    }
  };

  const { instance } = await WebAssembly.instantiate(wasm, { mythos });
  exports = instance.exports;
  try {
    exports.main();
  } catch (error) {
    // Each browser has its own error for a full call stack.
    if (error instanceof RangeError || error.name === "InternalError") {
      throw new MythosError(TOO_DEEP);
    }
    throw error;
  }
}
