// Runs a program on your own computer, for the myth command: ECHO goes to the
// terminal, and OFFER asks there.
import { createInterface } from 'node:readline';
import { MessageChannel, Worker } from 'node:worker_threads';
import { Computer } from './computer.mjs';

const MAX_WAITING = 2 ** 20; // characters that aren't shown yet

/**
 * Runs a program and resolves to how it ended: {type: "done"}, or {type:
 * "failed", message, file, line, char_line}. `echo` gets each line and can give
 * back a promise when it needs time, `offer` gives the next answer.
 */
export function run(wasm, { echo, offer, computer = new Computer() }) {
  const shared = new SharedArrayBuffer(8);
  const counts = new Int32Array(shared);
  const { port1, port2 } = new MessageChannel();
  const worker = new Worker(new URL('thread.mjs', import.meta.url), {
    workerData: { wasm, answers: port2, shared, maxWaiting: MAX_WAITING },
    transferList: [port2],
    env: {},
    resourceLimits: { maxOldGenerationSizeMb: 256 }
  });

  const answer = async work => {
    let message;
    try {
      message = { value: await work() };
    } catch (error) {
      message = { error: error.message };
    }
    port1.postMessage(message);
    Atomics.add(counts, 0, 1);
    Atomics.notify(counts, 0);
  };

  const { promise, resolve } = Promise.withResolvers();
  let shown = Promise.resolve();
  worker.on('message', message => {
    if (message.type === 'echo') {
      shown = shown.then(() => echo(message.text)).then(() => {
        Atomics.sub(counts, 1, message.text.length + 1);
        Atomics.notify(counts, 1);
      });
    } else if (message.type === 'offer') {
      answer(() => shown.then(offer));
    } else if (message.type === 'call') {
      answer(() => computer.call(message.name, message.values));
    } else {
      shown.then(() => resolve(message));
    }
  });
  const failed = message => shown.then(() => resolve({ type: 'failed', message, file: 0, line: 0, char_line: 0 }));
  worker.on('error', error => failed(error.code === 'ERR_WORKER_OUT_OF_MEMORY' ? 'The program ran out of memory' : error.message));
  worker.on('exit', () => failed('The program ended unexpectedly'));
  return promise.finally(() => {
    port1.close();
    return worker.terminate();
  });
}

const NOTHING_LEFT = 'The program wants an answer, but there is nothing left to read';

/** Runs a program in this terminal, and gives back 0 when all went well. The
 * `places` say where each file of the program is, for an error. */
export async function runHere(wasm, places, trust) {
  const { stdin, stdout } = process;
  const show = text => new Promise(resolve => stdout.write(text, resolve));
  // Who reads this stopped, like head does
  stdout.on('error', () => process.exit(0));
  const stop = () => {
    console.error('Stopped');
    process.exit(130);
  };
  process.on('SIGINT', stop);

  let reader, lines;
  const offer = async () => {
    if (!reader) {
      reader = createInterface({ input: stdin, output: stdin.isTTY ? stdout : undefined, prompt: '> ' });
      reader.on('SIGINT', stop);
      lines = reader[Symbol.asyncIterator]();
    }
    if (stdin.isTTY) reader.prompt();
    const { value, done } = await lines.next();
    if (done) throw new Error(NOTHING_LEFT);
    return value;
  };

  const end = await run(wasm, {
    echo: text => show(`${stdout.isTTY ? visible(text) : text}\n`),
    offer,
    computer: new Computer('.', { trust })
  });
  reader?.close();
  if (end.type === 'done') return 0;
  const place = end.line ? `${places[end.file]}:${end.line}:${end.char_line}` : places[0];
  console.error(end.message === NOTHING_LEFT ? end.message : `${place} ${end.message}`);
  return 1;
}

/** Some characters are orders to a terminal, like one to change its title or
 * to put something in the clipboard. A program can't use those. */
// eslint-disable-next-line no-control-regex
export const visible = text => text.replace(/[\0-\x08\x0b-\x1f\x7f-\x9f]/g, '\ufffd');
