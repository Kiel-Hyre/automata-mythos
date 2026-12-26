import { readFileSync } from 'node:fs';
import * as path from 'node:path';
import { fingerprint } from '../build.mjs';
import { equal, ROOT, test } from './tools.mjs';

test('compiler.wasm is made from the Rust code that is here', () => {
  const module = new WebAssembly.Module(readFileSync(path.join(ROOT, 'myth/compiler.wasm')));
  const [made] = WebAssembly.Module.customSections(module, 'sources');
  equal(Buffer.from(made ?? []).toString(), fingerprint(), 'Run this in the folder myth: node build.mjs');
});
