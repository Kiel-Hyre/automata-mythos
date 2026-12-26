// What the myth command does, see bin/myth.mjs.
import { readFileSync, writeFileSync } from 'node:fs';
import * as path from 'node:path';
import { parseArgs } from 'node:util';
import { compile, format } from './compiler.mjs';
import { compileFolder } from './project.mjs';
import { runHere } from './runner/run.mjs';

const HELP = `Compiles and runs Mythos programs.

  myth hello.myth                  compile it, and show the steps
  myth hello.myth --run            compile and run it, and only show what it shows
  myth hello.myth --compile --run  both

  --format   tidy the spacing of the file first
  --wat      show the WebAssembly that it compiles to
  --trust    let the program use all files and settings of this computer, and not
             only the files in the folder that you are in
  --version  show which Mythos this is
  --help     show this`;

const OPTIONS = Object.fromEntries(['compile', 'run', 'format', 'wat', 'trust', 'version', 'help'].map(
  name => [name, { type: 'boolean', default: false }]));

const say = message => {
  console.error(message);
  return 1;
};

/** What someone typed after myth, or a number to end with. */
export function parse(given) {
  let found;
  try {
    found = parseArgs({ args: given, options: OPTIONS, allowPositionals: true });
  } catch (error) {
    say(`${error.message.split('. ')[0]}. Try: myth --help`);
    return 2;
  }
  const { values, positionals } = found;
  if (values.version) {
    console.log(`Mythos ${JSON.parse(readFileSync(new URL('package.json', import.meta.url), 'utf8')).version}`);
    return 0;
  }
  if (values.help || !positionals.length) {
    console.log(HELP);
    return values.help ? 0 : 2;
  }
  if (positionals.length > 1) {
    say('Say one file, the one with the OLYMPUS. It can SUMMON the others');
    return 2;
  }
  return { ...values, file: positionals[0] };
}

/** Gives back 0 when all went well, for the shell. */
export async function main(options) {
  const { file } = options;
  let source;
  try {
    source = readFileSync(file, 'utf8').replace(/^\ufeff/, '');
  } catch (error) {
    return say(`Can't read ${file}: ${error.code === 'ENOENT' ? 'there is no such file' : error.message}`);
  }

  const name = path.basename(file, path.extname(file));
  if (options.format) {
    const { text } = format(source, name);
    if (text !== null && text !== source) {
      writeFileSync(file, text);
      source = text;
      say(`${file}: formatted`);
    }
  }

  const folder = path.dirname(file);
  const result = compileFolder(folder, name, source, compile);
  const place = other => (other === name ? file : path.join(folder, ...other.split('.')) + '.myth');
  for (const { code, file: other, line, char_line, message } of [...result.errors, ...result.warnings]) {
    say(`${place(other)}:${line}:${char_line} ${code}: ${message}`);
  }
  if (result.errors.length) {
    return say(`${result.errors.length} error${result.errors.length === 1 ? '' : 's'}, so it can't run`);
  }
  if (options.wat) console.log(result.wat);
  if (options.compile || !(options.run || options.wat)) {
    for (const step of result.steps) console.log(step.name.padEnd(16) + step.detail);
  }
  return options.run ? runHere(result.wasm, result.files.map(place), options.trust) : 0;
}
