#!/usr/bin/env node
// The myth command. It starts itself again in a locked Node, unless you trust
// the program with everything.
import * as path from 'node:path';
import { fileURLToPath } from 'node:url';
import { checkNode, startLocked } from '../runner/lock.mjs';

checkNode();
const { main, parse } = await import('../cli.mjs');
const options = parse(process.argv.slice(2));

if (typeof options === 'number') {
  process.exitCode = options;
} else if (options.trust || process.permission) {
  process.exitCode = await main(options);
} else {
  const file = path.resolve(options.file);
  startLocked(fileURLToPath(import.meta.url), process.argv.slice(2), {
    read: [process.cwd(), path.dirname(file)],
    write: [...(options.run ? [process.cwd()] : []), ...(options.format ? [file] : [])]
  });
}
