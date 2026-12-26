// Answers one question per line, in JSON: [function, before, after, files]
import readline from "node:readline";
import * as words from "../../../../src/editor/words.mjs";

for await (const line of readline.createInterface({ input: process.stdin })) {
  const [name, ...values] = JSON.parse(line);
  const found = words[name];
  console.log(
    JSON.stringify(
      typeof found === "function" ? found(...values) : Object.keys(found)
    )
  );
}
