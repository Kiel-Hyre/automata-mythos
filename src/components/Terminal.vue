<template>
  <div class="terminal" ref="screen" role="log" @click="focus">
    <div v-if="status === 'idle'" class="terminal-note">
      Press Run to see what your myth does, or type a command. help shows all of
      them.
    </div>
    <template v-for="(line, index) in lines">
      <div
        v-if="line.kind === 'step'"
        :key="index"
        class="terminal-step"
        :class="{ 'terminal-error': !line.success }"
      >
        <span class="terminal-mark" v-text="line.success ? '✓' : '✗'" />
        <span class="terminal-name" v-text="line.name" />
        <span class="terminal-detail" v-text="line.detail" />
        <span class="terminal-time">{{ line.milliseconds.toFixed(2) }} ms</span>
      </div>
      <div
        v-else-if="line.kind === 'command'"
        :key="index"
        class="terminal-command"
      >
        <span class="terminal-call" v-text="line.text" />
        <span class="terminal-detail" v-text="line.detail" />
      </div>
      <button
        v-else-if="line.line"
        :key="index"
        type="button"
        :class="`terminal-link terminal-${line.kind}`"
        @click="$emit('locate', line)"
        v-text="line.text"
      />
      <div
        v-else
        :key="index"
        :class="`terminal-${line.kind}`"
        v-text="line.text"
      />
    </template>
    <div v-if="note" class="terminal-note" v-text="note" />
    <!-- While a program is busy this can't be seen, but what you type is kept -->
    <form
      class="terminal-prompt"
      :class="{ 'terminal-busy': isBusy }"
      @submit.prevent="submit"
    >
      <span class="terminal-input" aria-hidden="true"
        >{{ isAnswer ? ">" : "$" }}&nbsp;</span
      >
      <input
        v-model="text"
        ref="input"
        class="terminal-answer"
        :aria-label="isAnswer ? 'Your answer' : 'Command'"
        :placeholder="isAnswer || typed.length ? '' : example"
        autocomplete="off"
        autocapitalize="off"
        spellcheck="false"
        @keydown="onKey"
      />
    </form>
  </div>
</template>

<script>
import { complete } from "@/commands.mjs";

const NOTES = {
  compiled: "Compiled. Press Run to start it.",
  running: "Running...",
  done: "The program ended.",
  stopped: "The program was stopped."
};

export default {
  name: "Terminal",
  props: {
    /**
     * What to show, each with a kind:
     * step: name, detail, milliseconds and success of a compile step
     * command: text, what the page really does, and detail, why
     * typed: text, a command like myth hello.myth
     * echo, input, note, error: text, and for some errors line and char_line
     */
    lines: { type: Array, required: true },
    paths: { type: Array, required: true }, // what Tab can fill in
    example: { type: String, required: true }, // a command to start with
    isQuiet: { type: Boolean, required: true }, // don't tell how it ended
    // idle, compiling, compiled, running, waiting, done, stopped or failed
    status: { type: String, required: true }
  },
  data: () => ({
    text: "",
    typed: [], // the commands up to now
    place: 0 // which of those is in the prompt, for the arrows
  }),
  computed: {
    note() {
      const isShown = !this.isQuiet || this.status === "stopped";
      return isShown ? NOTES[this.status] : "";
    },
    isAnswer() {
      return this.status === "waiting";
    },
    isBusy() {
      return ["compiling", "running"].includes(this.status);
    }
  },
  watch: {
    lines: "showEnd",
    status: "showEnd"
  },
  methods: {
    async showEnd() {
      await this.$nextTick();
      this.$refs.screen.scrollTop = this.$refs.screen.scrollHeight;
      if (this.isAnswer) this.$refs.input.focus();
    },
    focus() {
      // Not while text is selected, or it could never be copied
      if (!String(window.getSelection())) this.$refs.input.focus();
    },
    submit() {
      const { text } = this;
      if (this.isBusy || (!this.isAnswer && !text.trim())) return;
      this.text = "";
      if (this.isAnswer) return this.$emit("answer", text);
      if (text !== this.typed[this.typed.length - 1]) this.typed.push(text);
      this.place = this.typed.length;
      this.$emit("command", text);
    },
    onKey(event) {
      const { key, ctrlKey, target } = event;
      const isPlain = !event.shiftKey && !event.altKey && !event.metaKey;
      if (!isPlain) return;
      if (ctrlKey) {
        const isCopy = target.selectionStart !== target.selectionEnd;
        if (key === "c" && !isCopy) {
          this.text = "";
          this.$emit("stop");
        } else if (key === "l") this.$emit("command", "clear");
        else return;
      } else if (this.isAnswer || this.isBusy) return;
      else if (key === "Tab" && this.text) {
        const { line, options } = complete(this.text, this.paths);
        this.text = line;
        if (options.length) this.$emit("options", options);
      } else if (key === "ArrowUp" || key === "ArrowDown") {
        const place = this.place + (key === "ArrowUp" ? -1 : 1);
        if (place < 0 || place > this.typed.length) return;
        this.place = place;
        this.text = this.typed[place] || "";
      } else return;
      event.preventDefault();
    }
  }
};
</script>

<style scoped>
.terminal {
  height: 100%;
  overflow: auto;
  padding: 12px 16px;
  color: #eee;
  font-family: "Fira Mono", monospace;
  font-size: 0.875rem;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.terminal > div {
  min-height: 1.6em;
}
.terminal > .terminal-note {
  color: #b0b0b0;
  white-space: normal;
}
.terminal-step {
  display: flex;
  gap: 8px;
}
.terminal-command {
  display: flex;
  flex-wrap: wrap;
  gap: 0 2ch;
}
.terminal-call {
  color: #90caf9;
}
.terminal-command .terminal-detail {
  flex: none;
  max-width: 100%;
}
.terminal-step .terminal-mark {
  color: #81c784;
}
.terminal-step .terminal-name {
  flex: 0 0 15ch;
}
.terminal-detail {
  flex: 1;
}
.terminal-step .terminal-detail,
.terminal-command .terminal-detail,
.terminal-time {
  color: #b0b0b0;
}
.terminal-time {
  white-space: nowrap;
}
.terminal-prompt {
  display: flex;
}
.terminal-busy {
  opacity: 0;
}
.terminal-input,
.terminal-typed::before {
  color: #ffb74d;
}
.terminal-typed::before {
  content: "$ ";
}
div.terminal-input::before {
  content: "> ";
}
.terminal-error,
.terminal-error .terminal-mark,
.terminal-error .terminal-detail {
  color: #ff8a80;
}
.terminal-link {
  display: block;
  width: 100%;
  font: inherit;
  text-align: left;
  white-space: inherit;
}
.terminal-link:hover {
  text-decoration: underline;
}
.terminal-answer {
  flex: 1;
  min-width: 0;
  color: inherit;
  font: inherit;
  outline: none;
}
.terminal-answer::placeholder {
  color: #8c8c8c;
}
</style>
