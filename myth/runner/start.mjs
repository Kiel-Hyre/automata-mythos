// Runs a program that myth.exe compiled:
//
//   node start.mjs [--trust] program.wasm hello.myth other.myth ...
//
// The names after it are the files of the program, to say where an error is.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { checkNode, startLocked } from './lock.mjs';

checkNode();
const given = process.argv.slice(2);
const trust = given[0] === '--trust';
const [program, ...places] = trust ? given.slice(1) : given;

if (trust || process.permission) {
  const { runHere } = await import('./run.mjs');
  process.exitCode = await runHere(readFileSync(program), places, trust);
} else {
  startLocked(fileURLToPath(import.meta.url), given, { read: [process.cwd()], write: [process.cwd()] });
}
