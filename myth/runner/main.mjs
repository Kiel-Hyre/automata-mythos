// Runs one compiled program, for run.py. This process can't reach anything: no
// files, no network. It asks run.py for whatever the program needs, with one
// line of JSON per message:
//
//   from here  {type: "echo", text}, {type: "offer"}, {type: "call", name, values}
//   to here    {value} or {error}, after each offer and call
//
// The first line it gets is the program, in base64. The last one it sends is
// {type: "done"} or {type: "failed", message, file, line, char_line}.
import { readSync, writeSync } from "node:fs";
import { runMythos } from "./mythos.mjs";

const chunk = Buffer.alloc(1 << 16);
let rest = Buffer.alloc(0);

/** The next line. A program can't wait, so this stops everything until then. */
function receive() {
  const pieces = [];
  for (;;) {
    const end = rest.indexOf("\n");
    if (end >= 0) {
      pieces.push(rest.subarray(0, end));
      rest = rest.subarray(end + 1);
      return JSON.parse(Buffer.concat(pieces).toString());
    }
    pieces.push(rest);
    rest = Buffer.from(chunk.subarray(0, readSome()));
  }
}

function readSome() {
  try {
    const size = readSync(0, chunk);
    if (size) return size;
  } catch (error) {
    if (error.code !== "EOF") throw error;
  }
  process.exit(); // run.py is gone
}

function send(message) {
  const bytes = Buffer.from(
    JSON.stringify(message, (key, value) =>
      typeof value === "bigint" ? String(value) : value
    ) + "\n"
  );
  let done = 0;
  while (done < bytes.length) done += writeSync(1, bytes, done);
}

function ask(message) {
  send(message);
  const { value, error } = receive();
  if (error !== undefined) throw new Error(error);
  return value;
}

try {
  await runMythos(Buffer.from(receive(), "base64"), {
    echo: text => send({ type: "echo", text }),
    offer: () => ask({ type: "offer" }),
    call: (name, values) => ask({ type: "call", name, values })
  });
  send({ type: "done" });
} catch (error) {
  const { message, file = 0, line = 0, char_line = 0 } = error;
  send({ type: "failed", message, file, line, char_line });
}
