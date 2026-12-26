// Compiles Mythos programs and runs them, for the tests.
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import * as path from 'node:path';
import { check, compile, format } from '../compiler.mjs';
import { runMythos } from '../runner/mythos.mjs';

export { after, before, describe, test } from 'node:test';
export { check, compile, format };

const note = more => (more === undefined ? undefined : JSON.stringify(more));

export const ok = (value, more) => assert.ok(value, note(more));
export const equal = (found, wanted, more) => assert.deepEqual(found, wanted, note(more));
export const has = (all, part) => assert.ok(all?.includes(part), `${note(part)} is not in ${note(all)}`);
export const hasNot = (all, part) => assert.ok(!all.includes(part), `${note(part)} is in ${note(all)}`);
export const match = (text, pattern) => assert.match(text, pattern);
export const noMatch = (text, pattern) => assert.doesNotMatch(text, pattern);
export const throws = (work, pattern) => assert.throws(work, { message: pattern });

export const zip = (a, b) => a.map((item, i) => [item, b[i]]);
export const range = (start, end, step = 1) => (end === undefined
  ? range(0, start)
  : Array.from({ length: Math.max(0, Math.ceil((end - start) / step)) }, (_, i) => start + i * step));

export function olympus(body, summon) {
  return `${summon ? `SUMMON "${summon}"; ` : ''}OLYMPUS |<|\n${body}\n|>|\n`;
}

// computer.test.mjs has the real ones
function onlyWhatATestNeeds(name, values) {
  if (name === 'std.files.read') return values[0].replaceAll('|', '\n');
  if (name === 'std.time.clock') return Date.now(); // std.random starts with it
  throw new Error(`${name} doesn't work here`);
}

/** Runs a program and gives what it shows and what went wrong. `way` is for
 * compile. MYTH_WAY changes it for all of them, see stress.test.mjs. */
export function play(source, inputs = [], { files, call = onlyWhatATestNeeds, way = process.env.MYTH_WAY } = {}) {
  const { errors, wasm } = compile(source, 'main', files, undefined, way);
  equal(errors, []);
  const answers = [...inputs];
  const found = { output: [], error: null, line: 0, file: 0 };
  try {
    runMythos(wasm, {
      echo: text => found.output.push(text),
      offer: () => {
        if (!answers.length) throw new Error('input needed');
        return answers.shift();
      },
      call
    });
  } catch ({ message, line = 0, file = 0 }) {
    Object.assign(found, { error: message, line, file });
  }
  return found;
}

/** The program has to show these lines. */
export function prints(source, lines, { inputs, files } = {}) {
  const { output, error } = play(source, inputs, { files });
  equal([error, output], [null, lines]);
}

/** The program has to stop at this line, with a message that has this in it. */
export function fails(source, message, line, { inputs, files, file = 0 } = {}) {
  const answer = play(source, inputs, { files });
  has(answer.error ?? 'nothing went wrong', message);
  equal([answer.file, answer.line], [file, line]);
}

export const ROOT = path.resolve(import.meta.dirname, '../..');

/** The files in a folder and in the folders in it, by the name for SUMMON. */
export function filesIn(folder) {
  const files = readdirSync(folder, { recursive: true }).filter(name => name.endsWith('.myth'));
  return Object.fromEntries(files.map(name =>
    [name.slice(0, -5).replaceAll(path.sep, '.'), readFileSync(path.join(folder, name), 'utf8')]));
}

export const EXAMPLES = filesIn(path.join(ROOT, 'examples'));
export const LIBRARY = filesIn(path.join(ROOT, 'myth/library'));
