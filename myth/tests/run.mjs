// Runs programs for the tests, with the same code as the myth command.
// Reads one JSON request per line and answers each with one JSON line.
import { createInterface } from "node:readline";
import { runMythos } from "../runner/mythos.mjs";

for await (const request of createInterface({ input: process.stdin })) {
  const { wasm, inputs } = JSON.parse(request);
  const answer = { output: [], error: null, line: 0, file: 0 };
  try {
    await runMythos(Buffer.from(wasm, "base64"), {
      echo: line => answer.output.push(line),
      offer: () => {
        if (!inputs.length) throw new Error("input needed");
        return inputs.shift();
      },
      call: (name, values) => {
        // Only what a test needs. test_host.py has the real ones
        if (name === "std.files.read") return values[0].replaceAll("|", "\n");
        throw new Error(`${name} doesn't work here`);
      }
    });
  } catch (error) {
    answer.error = error.message;
    answer.line = error.line || 0;
    answer.file = error.file || 0;
  }
  console.log(JSON.stringify(answer));
}
