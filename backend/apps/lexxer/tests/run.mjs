// Runs programs for the tests, with the same code the browser uses.
// Reads one JSON request per line and answers each with one JSON line.
import { createInterface } from "node:readline";
import {
  InputNeeded,
  runMythos
} from "../../../../src/runtime/mythos.mjs";

for await (const request of createInterface({ input: process.stdin })) {
  const { wasm, inputs } = JSON.parse(request);
  const answer = { output: [], error: null, line: 0, file: 0 };
  try {
    await runMythos(Buffer.from(wasm, "base64"), {
      echo: line => answer.output.push(line),
      offer: () => (inputs.length ? inputs.shift() : null)
    });
  } catch (error) {
    answer.error =
      error instanceof InputNeeded ? "input needed" : error.message;
    answer.line = error.line || 0;
    answer.file = error.file || 0;
  }
  console.log(JSON.stringify(answer));
}
