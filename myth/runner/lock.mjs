// Starts Node again in a way that it can only use some folders. The files in
// this folder look at that too, so there are two locks.
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

/** Is this a Node that can do what is needed here? */
export function checkNode() {
  const [major, minor] = process.versions.node.split('.').map(Number);
  if (major > 22 || (major === 22 && minor >= 13)) return;
  console.error(`This needs Node.js 22.13 or newer, and you have ${process.versions.node}. Get it from https://nodejs.org`);
  process.exit(1);
}

/** Runs a script with only these folders, and ends when it does. */
export function startLocked(script, options, { read, write }) {
  const locks = [
    '--permission', '--allow-worker', '--disable-warning=SecurityWarning',
    ...[fileURLToPath(new URL('..', import.meta.url)), ...read].map(folder => `--allow-fs-read=${folder}`),
    ...write.map(folder => `--allow-fs-write=${folder}`)
  ];
  // Newer ones also have one for other computers. Without it std.http can't work
  if (process.allowedNodeEnvironmentFlags.has('--allow-net')) locks.push('--allow-net');
  const child = spawn(process.execPath, [...locks, script, ...options], { stdio: 'inherit' });
  process.on('SIGINT', () => {}); // the other one gets it too, and says so
  child.on('error', error => {
    console.error(`Node.js could not start: ${error.message}`);
    process.exit(1);
  });
  child.on('exit', code => process.exit(code ?? 130));
}
