// Makes compiler.wasm from the Rust code in src, with: node build.mjs
// It needs Rust from https://rustup.rs, and once this:
//   rustup target add wasm32-unknown-unknown
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import * as path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = import.meta.dirname;
const TARGET = 'wasm32-unknown-unknown';
const MAX_MEMORY = 1024 ** 3; // so a strange program can't use all of a computer

/** A number for all that compiler.wasm is made of. It is saved in there, so a
 * test can tell when someone changed the Rust code but forgot this. */
export function fingerprint() {
  const inside = folder => readdirSync(path.join(here, folder), { recursive: true, withFileTypes: true })
    .filter(file => file.isFile()).map(file => path.relative(here, path.join(file.parentPath, file.name)).replaceAll('\\', '/'));
  const hash = createHash('sha256');
  for (const file of ['Cargo.toml', 'Cargo.lock', ...inside('src').sort(), ...inside('library').sort()]) {
    hash.update(`${file}\n${readFileSync(path.join(here, file), 'utf8').replaceAll('\r\n', '\n')}\n`);
  }
  return hash.digest('hex');
}

/** A part of a WebAssembly file that is only information */
function section(name, text) {
  const size = number => (number < 128 ? [number] : [(number % 128) + 128, ...size(Math.floor(number / 128))]);
  const inside = [...size(name.length), ...Buffer.from(name), ...Buffer.from(text)];
  return Buffer.from([0, ...size(inside.length), ...inside]);
}

function build() {
  const made = process.env.CARGO_TARGET_DIR || path.join(here, 'target');
  const { status, error } = spawnSync('cargo', ['build', '--release', '--lib', '--target', TARGET], {
    cwd: here,
    stdio: 'inherit',
    env: { ...process.env, CARGO_TARGET_DIR: made, RUSTFLAGS: `-C link-arg=--max-memory=${MAX_MEMORY}` }
  });
  if (error) console.error("Can't start cargo. Get Rust from https://rustup.rs");
  if (status !== 0) return 1;
  const wasm = readFileSync(path.join(made, TARGET, 'release/mythos.wasm'));
  writeFileSync(path.join(here, 'compiler.wasm'), Buffer.concat([wasm, section('sources', fingerprint())]));
  console.log('Made compiler.wasm');
  return 0;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) process.exitCode = build();
