<template>
  <div class="terminal" ref="screen" role="log" @click="focus">
    <div v-if="status === 'idle'" class="terminal-note">
      Press Run to compile your myth and see what it does here.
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
    <form v-if="status === 'waiting'" class="d-flex" @submit.prevent="submit">
      <span class="terminal-input" aria-hidden="true">&gt;&nbsp;</span>
      <input
        v-model="answer"
        ref="answer"
        class="terminal-answer"
        aria-label="Your answer"
        autocomplete="off"
        autocapitalize="off"
        spellcheck="false"
      />
    </form>
    <div v-if="note" class="terminal-note" v-text="note" />
  </div>
</template>

<script>
const NOTES = {
  compiling: "Compiling...",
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
     * echo, input, note, error: text, and for some errors line and char_line
     */
    lines: { type: Array, required: true },
    // idle, compiling, running, waiting, done, stopped or failed
    status: { type: String, required: true }
  },
  data: () => ({ answer: "" }),
  computed: {
    note() {
      return NOTES[this.status];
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
      if (this.status === "waiting") this.$refs.answer.focus();
    },
    focus() {
      // Not while text is selected, or it could never be copied
      if (this.$refs.answer && !String(window.getSelection())) {
        this.$refs.answer.focus();
      }
    },
    submit() {
      this.$emit("answer", this.answer);
      this.answer = "";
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
.terminal-time {
  color: #b0b0b0;
}
.terminal-time {
  white-space: nowrap;
}
.terminal-input {
  color: #ffb74d;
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
</style>
