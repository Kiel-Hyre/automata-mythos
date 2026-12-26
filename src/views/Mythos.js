import { codemirror } from "vue-codemirror";
import { saveAs } from "file-saver";

import Terminal from "@/components/Terminal.vue";
import { showSuggestions, suggestWhileTyping, toAnnotation } from "@/editor";
import { Program } from "@/runtime/program";

const unixLines = text => text.replace(/\r\n?/g, "\n");

const exampleFiles = require.context("../../examples", false, /\.myth$/);
const EXAMPLES = exampleFiles.keys().map(path => ({
  name: path.slice(2, -".myth".length),
  code: unixLines(exampleFiles(path))
}));

// Tabs, in the order of Mythos.vue
const TERMINAL = 0;
const PROBLEMS = 1;

const MAX_ERRORS = 10; // in the terminal, the Problems tab has them all

export default {
  components: {
    codemirror,
    Terminal
  },
  data() {
    const code =
      localStorage.getItem("code") ??
      EXAMPLES.find(({ name }) => name === "hello").code;
    return {
      menus: [
        {
          name: "File",
          items: [
            { name: "New", action: this.newCode },
            { name: "Open...", shortcut: "Ctrl+O", action: this.open },
            { name: "Save", shortcut: "Ctrl+S", action: this.saveChanges },
            { name: "Download...", action: this.askFileName }
          ]
        },
        {
          name: "Examples",
          items: EXAMPLES.map(({ name, code }) => ({
            name: name.replace(/_/g, " "),
            action: () => this.mayReplace() && this.load(name, code)
          }))
        }
      ],
      cmOptions: {
        theme: "mbo",
        mode: "mythos",
        lineNumbers: true,
        gutters: ["CodeMirror-lint-markers", "CodeMirror-linenumbers"],
        lint: { getAnnotations: this.lint, async: true, delay: 400 },
        tabSize: 2,
        autofocus: true,
        lineWiseCopyCut: true,
        autoCloseBrackets: {
          pairs: '(){}[]||""',
          explode: "[]{}()"
        },
        matchBrackets: true,
        styleActiveLine: true,
        scrollbarStyle: "overlay",
        dragDrop: false,
        extraKeys: {
          Tab: cm => cm.replaceSelection("  ", "end"),
          "Ctrl-/": "toggleComment",
          "Cmd-/": "toggleComment",
          "Ctrl-Space": showSuggestions,
          // Those of the page, see onKey. CodeMirror shouldn't use them too
          "Ctrl-Enter": () => {},
          "Cmd-Enter": () => {},
          F11: cm => cm.setOption("fullScreen", !cm.getOption("fullScreen")),
          Esc: cm => cm.setOption("fullScreen", false)
        }
      },
      code,
      savedCode: code,
      // The last program that also exists as a file on the visitor's computer
      fileCode: null,
      filename: localStorage.getItem("name") || "Untitled",
      cursor: { line: 1, column: 1 },

      tab: TERMINAL,
      status: "idle", // see Terminal.vue
      lines: [],
      errors: [],
      warnings: [],
      tokens: [],
      wat: "",

      formatting: false,
      notice: "",
      showNotice: false,
      showDownload: false,
      downloadFileName: ""
    };
  },
  computed: {
    editor() {
      return this.$refs.codemirror.codemirror;
    },
    problems() {
      return this.errors.concat(this.warnings);
    },
    filenameWithType() {
      return `${this.filename}.myth`;
    },
    compiling() {
      return this.status === "compiling";
    },
    running() {
      return this.status === "running" || this.status === "waiting";
    },
    hasChanges() {
      return this.savedCode !== this.code;
    }
  },
  methods: {
    suggestWhileTyping,

    /** Send the program to the server, to "execute", "check" or "format" it. */
    async ask(action) {
      try {
        const { data } = await this.axios.post(
          `/api/lexxer/${action}/`,
          { raw_data: this.code },
          // A request that is refused still explains why in its errors
          { validateStatus: status => status === 200 || status === 400 }
        );
        return data;
      } catch (error) {
        const message = `The compiler can't be reached (${error.message})`;
        return {
          errors: [{ code: "server", line: 0, char_line: 0, message }],
          warnings: [],
          data: null
        };
      }
    },

    // Checking and formatting

    /** CodeMirror calls this when someone stops typing. */
    async lint(source, show, options, cm) {
      const isEmpty = !source.trim();
      const { errors, warnings } = isEmpty
        ? { errors: [], warnings: [] }
        : await this.ask("check");
      // Too late, there is a newer check on its way
      if (cm.getValue() !== source) return;
      this.errors = errors;
      this.warnings = warnings;
      show(
        cm,
        this.problems
          .filter(problem => problem.line)
          .map(problem => toAnnotation(cm, problem))
      );
    },
    async format() {
      if (this.formatting) return;
      const source = this.code;
      this.formatting = true;
      const { errors, data } = await this.ask("format");
      this.formatting = false;
      if (this.code !== source) return;
      if (errors.length) {
        this.errors = errors;
        this.warnings = [];
        this.tab = PROBLEMS;
        this.tell("Fix these first, then format");
      } else if (data.formatted === source) {
        this.tell("Already tidy");
      } else {
        this.replaceSpacing(data.formatted);
        this.tell("Formatted");
      }
    },
    /** Show the same program with other spacing, and the cursor in place. */
    replaceSpacing(formatted) {
      const cm = this.editor;
      const { left, top } = cm.getScrollInfo();
      const solid = text => text.replace(/\s/g, "").length;
      let ahead = solid(cm.getRange({ line: 0, ch: 0 }, cm.getCursor()));
      let index = 0;
      for (; ahead > 0; index++) ahead -= solid(formatted[index]);
      cm.operation(() => {
        cm.setValue(formatted);
        cm.setCursor(cm.posFromIndex(index), null, { scroll: false });
        cm.scrollTo(left, top);
      });
    },

    // Compiling and running

    async execute() {
      if (this.compiling) return;
      this.stop();
      this.clearResults();
      this.status = "compiling";
      this.tab = TERMINAL;
      const name = this.filenameWithType;
      const { errors, warnings, data } = await this.ask("execute");

      this.errors = errors;
      this.warnings = warnings;
      const steps = data ? data.steps : [];
      this.lines = [
        { kind: "note", text: `Compiling ${name}` },
        ...steps.map(step => ({ kind: "step", ...step }))
      ];
      if (data) {
        this.tokens = Object.freeze(data.lexical);
        this.wat = data.wat || "";
      }
      if (errors.length) return this.showErrors(errors);

      this.lines.push({ kind: "note", text: `Running ${name}` });

      const wasm = Uint8Array.from(atob(data.wasm), char =>
        char.charCodeAt(0)
      );
      this.program = new Program(wasm, {
        onLines: lines => {
          this.lines = this.lines.concat(Object.freeze(lines));
        },
        onResult: this.finish
      });
      this.status = "running";
      this.program.start();
    },
    showErrors(errors) {
      this.status = "failed";
      const shown = errors.slice(0, MAX_ERRORS).map(error => ({
        ...error,
        kind: "error",
        text: this.withLine(error)
      }));
      const more = errors.length - shown.length;
      if (more) {
        shown.push({ kind: "error", text: `And ${more} more, see Problems` });
      }
      this.lines = this.lines.concat(shown, {
        kind: "note",
        text: "Not run, because it didn't compile."
      });
    },
    withLine({ line, message }) {
      return line ? `Line ${line}: ${message}` : message;
    },
    finish({ type, message, line, char_line }) {
      this.status = type;
      if (type !== "failed") return;
      const error = { code: "runtime", line, char_line, message };
      this.errors = [error];
      this.lines = this.lines.concat({
        ...error,
        kind: "error",
        text: this.withLine(error)
      });
    },
    answer(text) {
      this.status = "running";
      this.program.answer(text);
    },
    stop() {
      if (this.program) this.program.stop();
      if (this.running) this.status = "stopped";
    },
    clearResults() {
      this.lines = [];
      this.errors = [];
      this.warnings = [];
      this.tokens = [];
      this.wat = "";
    },

    // Files

    /** This page keeps one program, so ask before that one is lost. */
    mayReplace() {
      const hasCopy =
        !this.code.trim() ||
        this.code === this.fileCode ||
        EXAMPLES.some(({ code }) => code === this.code);
      return (
        hasCopy ||
        confirm(
          `This page keeps one program at a time. Replace ${this.filenameWithType}?\n\n` +
            "Download it first if you want to keep it."
        )
      );
    },
    load(name, code) {
      this.stop();
      this.clearResults();
      this.status = "idle";
      this.tab = TERMINAL;
      this.rename(name);
      this.code = unixLines(code);
      this.editor.setValue(this.code);
      this.editor.clearHistory();
      this.editor.focus();
      this.store();
    },
    rename(name) {
      this.filename = name;
      localStorage.setItem("name", name);
    },
    store() {
      localStorage.setItem("code", this.code);
      this.savedCode = this.code;
    },
    saveChanges() {
      this.store();
      this.tell("Saved in this browser");
    },
    newCode() {
      if (this.mayReplace()) this.load("Untitled", "");
    },
    open() {
      if (this.mayReplace()) this.$refs.fileUpload.click();
    },
    uploadFile() {
      const file = this.$refs.fileUpload.files[0];
      // Forget the choice, so the same file can be opened again
      const forget = () => (this.$refs.fileUpload.value = "");
      if (!file || !file.name.endsWith(".myth")) return forget();

      const reader = new FileReader();
      reader.onload = () => {
        this.load(file.name.slice(0, -".myth".length), reader.result);
        this.fileCode = this.code;
        forget();
      };
      reader.readAsText(file);
    },
    askFileName() {
      this.downloadFileName = this.filename;
      this.showDownload = true;
    },
    download() {
      this.rename(this.downloadFileName.trim() || "Untitled");
      saveAs(
        new File([this.code], this.filenameWithType, {
          type: "text/plain;charset=utf-8"
        })
      );
      this.store();
      this.fileCode = this.code;
      this.showDownload = false;
    },

    // Moving around

    tell(notice) {
      this.notice = notice;
      this.showNotice = true;
    },
    locate({ line, char_line }) {
      if (!line) return;
      this.editor.focus();
      this.editor.setCursor({ line: line - 1, ch: char_line - 1 });
    },
    showCursor(cm) {
      const { line, ch } = cm.getCursor();
      this.cursor = { line: line + 1, column: ch + 1 };
    },
    onKey(event) {
      const { code, key, ctrlKey, metaKey, shiftKey, altKey } = event;
      const actions = {
        s: this.saveChanges,
        o: this.open,
        r: this.execute,
        Enter: this.execute
      };
      const action =
        ctrlKey || metaKey
          ? !shiftKey && !altKey && actions[key]
          : shiftKey && altKey && code === "KeyF" && this.format;
      if (!action) return;
      event.preventDefault();
      action();
    }
  },
  watch: {
    downloadFileName(name) {
      // Characters that can't be in the name of a file
      const allowed = name.replace(/[~"#%&*:<>?/\\{|}]+/g, "");
      if (allowed !== name) {
        this.$nextTick(() => (this.downloadFileName = allowed));
      }
    },
    tab(tab) {
      // A hidden terminal can't scroll
      if (tab === TERMINAL) this.$refs.terminal.showEnd();
    }
  },
  mounted() {
    window.addEventListener("keydown", this.onKey);
    this.editor.clearHistory();
  },
  beforeDestroy() {
    window.removeEventListener("keydown", this.onKey);
    this.stop();
  }
};
