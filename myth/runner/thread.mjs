// The thread that a program runs in, for run.mjs. It can be busy or wait all it
// wants, while the other side reads what someone types or asks something of
// another computer.
import { parentPort, receiveMessageOnPort, workerData } from 'node:worker_threads';
import { runMythos } from './mythos.mjs';

const { wasm, answers, shared, maxWaiting } = workerData;
// How many answers came, and how many characters wait to be shown
const [ANSWERED, WAITING] = [0, 1];
const counts = new Int32Array(shared);

function ask(message) {
  const before = Atomics.load(counts, ANSWERED);
  parentPort.postMessage(message);
  Atomics.wait(counts, ANSWERED, before);
  const { value, error } = receiveMessageOnPort(answers).message;
  if (error !== undefined) throw new Error(error);
  return value;
}

function echo(text) {
  parentPort.postMessage({ type: 'echo', text });
  // Don't go on much faster than someone can show it
  for (let waiting = Atomics.add(counts, WAITING, text.length + 1); waiting > maxWaiting; waiting = Atomics.load(counts, WAITING)) {
    Atomics.wait(counts, WAITING, waiting);
  }
}

try {
  runMythos(wasm, {
    echo,
    offer: () => ask({ type: 'offer' }),
    call: (name, values) => ask({ type: 'call', name, values })
  });
  parentPort.postMessage({ type: 'done' });
} catch ({ message, file = 0, line = 0, char_line = 0 }) {
  parentPort.postMessage({ type: 'failed', message, file, line, char_line });
}
