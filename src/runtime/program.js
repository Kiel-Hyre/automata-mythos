/**
 * Runs a compiled program in a worker, so that an endless loop can't freeze
 * the page and can be stopped.
 *
 * A program can't pause halfway to wait for someone to type. When OFFER finds
 * nothing to read the worker ends, and once there is an answer the program
 * starts again with every answer so far. It does the same thing every time, so
 * the lines that are already on the screen can be skipped.
 */
export class Program {
  /**
   * @param {Uint8Array} wasm the compiled program
   * @param {(lines: {kind: string, text: string}[]) => void} onLines new lines
   * @param {(result: {type: string}) => void} onResult "done", "waiting" for
   *   an answer, or "failed" with a message, line and char_line
   */
  constructor(wasm, { onLines, onResult }) {
    this.wasm = wasm;
    this.onLines = onLines;
    this.onResult = onResult;
    this.answers = [];
    this.shown = 0;
    this.worker = null;
  }

  start() {
    this.stop();
    let skip = this.shown;
    const worker = new Worker(new URL("./worker.js", import.meta.url));
    this.worker = worker;

    worker.onmessage = ({ data }) => {
      if (data.type === "lines") {
        const fresh = data.lines.slice(skip);
        skip = Math.max(0, skip - data.lines.length);
        this.shown += fresh.length;
        if (fresh.length) this.onLines(fresh);
      } else {
        this.stop();
        this.onResult(data);
      }
    };
    worker.onerror = event => {
      this.stop();
      this.onResult({
        type: "failed",
        message: event.message || "The program could not be started",
        line: 0,
        char_line: 0
      });
    };
    worker.postMessage({ wasm: this.wasm, inputs: this.answers });
  }

  answer(text) {
    this.answers.push(text);
    this.start();
  }

  stop() {
    if (this.worker) this.worker.terminate();
    this.worker = null;
  }
}
