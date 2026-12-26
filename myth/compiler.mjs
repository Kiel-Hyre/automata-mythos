// Runs the compiler. It is written in Rust, in the folder src, and made into
// compiler.wasm with build.mjs. Every call gets a new copy of it, so nothing of
// one program is left when the next one comes.
import { readFileSync } from 'node:fs';

const compiler = new WebAssembly.Module(readFileSync(new URL('compiler.wasm', import.meta.url)));

function ask(...texts) {
  const { exports } = new WebAssembly.Instance(compiler, { outside: { now: () => performance.now() } });
  const parts = texts.map(text => Buffer.from(String(text)));
  const size = parts.reduce((sum, part) => sum + 4 + part.length, 0);
  const start = exports.room(size);
  let at = start;
  for (const part of parts) {
    new DataView(exports.memory.buffer).setUint32(at, part.length, true);
    new Uint8Array(exports.memory.buffer).set(part, at + 4);
    at += 4 + part.length;
  }
  let answer;
  try {
    answer = exports.answer(start, size) >>> 0;
  } catch (error) {
    // It can only have so much memory, see build.mjs. A list that grows asks
    // for twice as much, so it can stop long before that
    const isFull = exports.memory.buffer.byteLength > 200_000_000;
    throw new Error(isFull ? 'This program is too big to compile'
      : 'The compiler broke down. That is a mistake in the compiler, not in your program', { cause: error });
  }
  const view = new DataView(exports.memory.buffer);
  const [text, program] = [view.getUint32(answer, true), view.getUint32(answer + 4, true)];
  const bytes = Buffer.from(exports.memory.buffer, answer + 8, text + program);
  return [JSON.parse(bytes.toString('utf8', 0, text)), program ? Uint8Array.from(bytes.subarray(text)) : null];
}

/**
 * Compiles a program without running it. `files` has the text of the others by
 * the name that SUMMON uses, and `memory` is how many bytes the program gets.
 * For the tests, `way` can be "plain", which doesn't make it smaller and faster,
 * or "stressed", which also gives memory back at every chance.
 */
export function compile(source, name = 'main', files = {}, memory = 2 ** 28, way = '') {
  const [found, wasm] = ask(`compile ${way}`.trim(), memory, name, source, ...Object.entries(files).flat());
  return { ...found, wasm };
}

/** Only finds what is wrong in a program. */
export function check(source, name = 'main', files = {}) {
  return ask('check', 0, name, source, ...Object.entries(files).flat())[0];
}

/** The tidy `text` of a program, which is null when it has `errors`. */
export function format(source, name = 'main') {
  return ask('format', 0, name, source)[0];
}
