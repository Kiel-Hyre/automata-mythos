// The other files of a program, for SUMMON.
import { readdirSync, readFileSync } from 'node:fs';
import * as path from 'node:path';

const MAX_FILES = 200; // to look for tips in

/** The text of the file that a name stands for: "heroes" is heroes.myth, and
 * "monsters.sea" is monsters/sea.myth. Undefined when there is none. */
function readFile(folder, name) {
  if (!/^[\w-]+(\.[\w-]+)*$/.test(name)) return undefined;
  try {
    return readFileSync(`${path.join(folder, ...name.split('.'))}.myth`, 'utf8').replace(/^\ufeff/, '');
  } catch {
    return undefined;
  }
}

/** The names of what is in a folder, and in the folders in it. */
function names(folder, before = '') {
  let items;
  try {
    items = readdirSync(path.join(folder, before), { withFileTypes: true });
  } catch {
    return [];
  }
  const files = items.filter(item => item.isFile() && item.name.endsWith('.myth')).map(item => before + item.name.slice(0, -5));
  if (before) return files.map(name => name.replace('/', '.'));
  const folders = items.filter(item => item.isDirectory() && /^[\w-]+$/.test(item.name) && item.name !== 'node_modules');
  return [...files, ...folders.slice(0, MAX_FILES).flatMap(item => names(folder, `${item.name}/`))];
}

/** Compiles a file together with the ones that it needs. */
export function compileFolder(folder, name, source, compile) {
  const files = {};
  const add = other => {
    const text = other === name || Object.hasOwn(files, other) ? undefined : readFile(folder, other);
    if (text !== undefined) files[other] = text;
    return text !== undefined;
  };
  let result = compile(source, name, files);
  // Every file can ask for more of them
  while (result.missing.filter(add).length) result = compile(source, name, files);
  // Something can be in a file that nobody asked for, and then there is a tip
  if (result.errors.length && names(folder).slice(0, MAX_FILES).filter(add).length) {
    result = compile(source, name, files);
  }
  return result;
}
