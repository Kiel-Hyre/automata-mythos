// Runs one program away from the page, see program.js
import { InputNeeded, MythosError, runMythos } from "./mythos.mjs";

const MAX_LINES = 10000;
const SEND_EVERY = 50; // milliseconds

self.onmessage = async ({ data: { wasm, inputs } }) => {
  let waiting = [];
  let count = 0;
  let lastSent = 0;

  const send = () => {
    if (waiting.length) self.postMessage({ type: "lines", lines: waiting });
    waiting = [];
    lastSent = Date.now();
  };

  const add = (kind, text) => {
    count += 1;
    if (count > MAX_LINES) {
      throw new MythosError(
        `Stopped after ${MAX_LINES} lines. Does a loop never end?`
      );
    }
    waiting.push({ kind, text });
    // One message per line would keep the page too busy
    if (Date.now() - lastSent > SEND_EVERY) send();
  };

  let result = { type: "done" };
  try {
    await runMythos(wasm, {
      echo: text => add("echo", text),
      offer: () => {
        if (!inputs.length) return null;
        const text = inputs.shift();
        add("input", text);
        return text;
      }
    });
  } catch (error) {
    result =
      error instanceof InputNeeded
        ? { type: "waiting" }
        : {
            type: "failed",
            message: error.message,
            file: error.file || 0,
            line: error.line || 0,
            char_line: error.char_line || 0
          };
  }
  send();
  self.postMessage(result);
};
