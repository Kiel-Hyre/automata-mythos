// Answers one question per line: [program before the cursor, program after it]
import readline from "node:readline";
import {
  BUILTINS,
  WORDS,
  suggest
} from "../../../../src/editor/words.mjs";

console.log(JSON.stringify([Object.keys(WORDS), Object.keys(BUILTINS)]));
for await (const line of readline.createInterface({ input: process.stdin })) {
  const { options } = suggest(...JSON.parse(line));
  console.log(JSON.stringify(options.map(({ text }) => text)));
}
