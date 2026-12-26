// Compiles or runs one program for a web page, so for someone you don't know.
// It gets a line of JSON and answers with lines of JSON:
//
//   {action: "compile", "check" or "format", name, source, files}
//       one line: {success, errors, warnings, data}
//   {action: "run", name, source, files, saved}
//       the same line, and then what the program does:
//       {type: "echo", text}, {type: "offer"} which waits for a line with a
//       text in JSON, and at the end {type: "done"} or {type: "failed", message,
//       file, line, char_line}. An offer and the end have `saved`: the files
//       that changed since the last time, with null for one that is gone.
//
// Start it with node --permission --allow-fs-read=<this folder>. Then Node itself
// refuses to use other files, programs or threads. It has no time limit: who
// starts it has to stop it.
import { readSync, writeSync } from 'node:fs';
import { answer } from './page.mjs';

const chunk = Buffer.alloc(1 << 16);
let rest = Buffer.alloc(0);

const readSome = () => {
  try {
    const size = readSync(0, chunk);
    if (size) return size;
  } catch (error) {
    if (error.code !== 'EOF') throw error;
  }
  return process.exit(); // nobody is there any more
};
/** The next line. A program can't wait, so this stops everything until then. */
const receive = () => {
  const pieces = [];
  for (;;) {
    const end = rest.indexOf('\n');
    pieces.push(end < 0 ? rest : rest.subarray(0, end));
    if (end >= 0) {
      rest = rest.subarray(end + 1);
      return JSON.parse(Buffer.concat(pieces).toString());
    }
    rest = Buffer.from(chunk.subarray(0, readSome()));
  }
};
const send = message => {
  const bytes = Buffer.from(`${JSON.stringify(message)}\n`);
  for (let done = 0; done < bytes.length;) done += writeSync(1, bytes, done);
};
answer(receive(), { send, ask: receive });
