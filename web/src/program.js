/**
 * A program that runs on the server. This only passes on what someone types,
 * and tells what the program does as it happens.
 */
export class Program {
  /**
   * @param {(answer: object) => void} onCompiled the same as compile/ answers,
   *   once, before anything else
   * @param {(lines: {kind: string, text: string}[]) => void} onLines
   * @param {(message: object) => void} onOffer it waits for an answer. saved
   *   has the files that it changed up to now
   * @param {(result: {type: string}) => void} onEnd "done", or "failed" with a
   *   message, file, line and char_line, and also with saved
   */
  constructor({ onCompiled, onLines, onOffer, onEnd }) {
    Object.assign(this, { onCompiled, onLines, onOffer, onEnd });
    this.id = null;
    this.connection = new AbortController();
  }

  /** @param {object} request the text of the program and its other files */
  async start(request) {
    try {
      const response = await this.send("/api/lexxer/run/", request);
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let text = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        // One line of JSON for each message. The last one can still be half
        const lines = (text + decoder.decode(value, { stream: true })).split(
          "\n"
        );
        text = lines.pop();
        this.receive(lines.filter(Boolean).map(line => JSON.parse(line)));
        if (this.isEnded) return;
      }
      throw new Error("it stopped answering");
    } catch (error) {
      if (this.connection.signal.aborted) return;
      this.end({
        type: "failed",
        message: `The server can't be reached (${error.message})`
      });
    }
  }

  receive(messages) {
    let lines = [];
    for (const { type, ...message } of messages) {
      if (type === "echo") lines.push({ kind: "echo", text: message.text });
      else {
        // In the order that they came
        if (lines.length) this.onLines(lines);
        lines = [];
        if (type === "compiled") {
          this.id = message.run;
          this.onCompiled(message);
          if (!this.id) this.isEnded = true;
        } else if (type === "offer") this.onOffer(message);
        else this.end({ type, ...message });
      }
    }
    if (lines.length) this.onLines(lines);
  }

  end(result) {
    this.isEnded = true;
    this.onEnd(result);
  }

  async answer(text) {
    this.onLines([{ kind: "input", text }]);
    try {
      await this.send(`/api/lexxer/run/${this.id}/answer/`, { text });
    } catch (error) {
      if (!this.connection.signal.aborted) {
        const message = `The answer didn't arrive (${error.message})`;
        this.stop();
        this.end({ type: "failed", message });
      }
    }
  }

  async send(address, body) {
    const response = await fetch(address, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: this.connection.signal
    });
    // A request that is refused still explains why, like in ask()
    if (!response.ok && response.status !== 400) {
      throw new Error(`error ${response.status}`);
    }
    return response;
  }

  /** The server stops a program when nobody listens to it any more. */
  stop() {
    this.connection.abort();
  }
}
