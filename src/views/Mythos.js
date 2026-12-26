import { CodeMirror, codemirror } from "vue-codemirror";
import { saveAs } from "file-saver";

import FileList from "@/components/FileList.vue";
import FileTabs from "@/components/FileTabs.vue";
import SplitPanes from "@/components/SplitPanes.vue";
import Terminal from "@/components/Terminal.vue";
import {
  helpAtCursor,
  hideParameters,
  showParameters,
  showSuggestions,
  suggestWhileTyping,
  toAnnotation
} from "@/editor";
import {
  hasOlympus,
  mainFile,
  pathOf,
  renameSummoned,
  summonedBy
} from "@/editor/words.mjs";
import {
  EXAMPLES,
  KEY,
  freeName,
  hasCopy,
  loadFiles,
  storeFiles,
  toFile
} from "@/files";
import { HELP, inFolder, plainPath, readMyth, wordsOf } from "@/commands.mjs";
import { Program } from "@/program";
import { recall, remember } from "@/storage";
import { version } from "../../package.json";

// Tabs, in the order of Mythos.vue
const TERMINAL = 0;
const PROBLEMS = 1;
const GUIDE = 4;

const SAVED = "saved"; // files that programs made, by name
const MAX_SAVED = 1000000; // characters, see Files in myth/page.mjs

const DOCUMENTS = [
  { name: "tutorial", title: "First steps" },
  { name: "language", title: "The language" },
  { name: "editor", title: "The editor" },
  { name: "compiler", title: "The compiler" }
];

const MAX_ERRORS = 10; // in the terminal, the Problems tab has them all
// What runs.py starts, for every request
const NODE =
  "node --permission --allow-fs-read=myth --max-old-space-size=256 " +
  "myth/locked.mjs";
const MAX_LINES = 30000; // in there, of all programs together

/** What an empty file shows. */
const startingHelp = name => `Write a program here:

  OLYMPUS |<|
    ECHO("Hello!");
  |>|

Or write QUESTs and CHESTs for your other files. Those get them
with SUMMON "${name}"; at the top.`;

/** How many files an example has, when there are more. */
function countFiles(code) {
  const own = name => (EXAMPLES.has(name) ? filesOf(EXAMPLES.get(name)) : []);
  const filesOf = text =>
    summonedBy(text).flatMap(name => [name, ...own(name)]);
  const others = new Set(filesOf(code).filter(name => EXAMPLES.has(name)));
  return others.size ? `${others.size + 1} files` : "";
}

export default {
  components: {
    codemirror,
    FileList,
    FileTabs,
    Guide: () => import("@/components/Guide.vue"),
    SplitPanes,
    Terminal
  },
  data() {
    return {
      menus: [
        {
          name: "File",
          items: [
            { name: "New...", action: () => this.askName(null) },
            { name: "Open...", shortcut: "Ctrl+O", action: this.open },
            { name: "Rename...", action: () => this.askName(this.file) },
            { name: "Download", action: this.download }
          ]
        },
        {
          name: "Examples",
          // The others are only there to be summoned
          items: [...EXAMPLES]
            .filter(([, code]) => hasOlympus(code))
            .map(([name, code]) => ({
              name: name.replace(/_/g, " "),
              shortcut: countFiles(code),
              action: () => this.openExample(name)
            }))
        },
        {
          name: "Guide",
          items: [
            ["First steps", "tutorial"],
            ["Use several files", "language", "summon-several-files"],
            ["Copy a CHEST or array", "language", "gemini-a-full-copy"],
            ["Convert values", "language", "from-one-type-to-another"],
            ["Everything in the language", "language"],
            ["The editor", "editor"],
            ["How the compiler works", "compiler"]
          ].map(([name, document, section]) => ({
            name,
            action: () => this.openGuide(document, section)
          }))
        }
      ],
      cmOptions: {
        theme: "mbo",
        mode: "mythos",
        lineNumbers: true,
        gutters: ["CodeMirror-lint-markers", "CodeMirror-linenumbers"],
        lint: { getAnnotations: this.lint, async: true, delay: 400 },
        otherFiles: () => this.otherFiles(),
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
          "Shift-Ctrl-Space": cm => showParameters(cm, true),
          // Those of the page, see onKey. CodeMirror shouldn't use them too
          "Ctrl-Enter": () => {},
          "Cmd-Enter": () => {},
          F11: cm => cm.setOption("fullScreen", !cm.getOption("fullScreen")),
          Esc: cm => {
            hideParameters(cm);
            cm.setOption("fullScreen", false);
          }
        }
      },
      ...loadFiles(), // files, openIds and activeId
      saved: recall(SAVED, {}), // for std.files: {"notes.txt": text}
      shown: "", // the one of those that is on the screen
      cursor: { line: 1, column: 1 },

      showFiles: recall("show-files", window.innerWidth > 800),
      isBottom: recall("results", "right") === "bottom",
      tab: TERMINAL,
      status: "idle", // see Terminal.vue
      lines: [],
      errors: [],
      warnings: [],
      tokens: [],
      wat: "",
      mainName: "", // the file that was compiled
      willRun: false, // and should it run after that?
      isTyped: false, // did someone type a command, or press a button?

      formatting: false,
      notice: "",
      showNotice: false,
      documents: DOCUMENTS,
      guide: { document: "tutorial", section: "" },
      isGuideOpened: false,
      showNaming: false,
      renamed: null, // the file that gets another name
      renamedFolder: "", // or the folder
      newName: ""
    };
  },
  computed: {
    editor() {
      return this.$refs.codemirror.codemirror;
    },
    file() {
      return this.files.find(({ id }) => id === this.activeId);
    },
    openFiles() {
      return this.openIds.map(id => this.files.find(file => file.id === id));
    },
    code: {
      get() {
        return this.file.code;
      },
      set(code) {
        this.file.code = code;
      }
    },
    isNarrow() {
      return this.$vuetify.breakpoint.width <= 800;
    },
    isStacked() {
      return this.isBottom || this.isNarrow;
    },
    problems() {
      return this.errors.concat(this.warnings);
    },
    compiling() {
      return this.status === "compiling";
    },
    running() {
      return this.status === "running" || this.status === "waiting";
    },
    namingTitle() {
      if (this.renamedFolder) return "Rename the folder";
      return this.renamed ? "Rename" : "New file";
    },
    nameProblem() {
      const name = this.toName(this.newName);
      if (!name || /[/\\]\s*$/.test(this.newName)) return "Type a name";
      const problems = this.renamedFolder
        ? this.filesIn(this.renamedFolder).map(file =>
            this.takenBy(this.nameIn(name, file), file)
          )
        : [this.takenBy(name, this.renamed)];
      return problems.find(Boolean) || "";
    },
    mainToRun() {
      return this.fileToRun().name;
    },
    /** What the commands of the terminal can use. */
    paths() {
      const own = this.files.filter(({ isLibrary }) => !isLibrary);
      return own
        .map(({ name }) => pathOf(name))
        .concat(Object.keys(this.saved));
    }
  },
  methods: {
    suggestWhileTyping,
    hideParameters,
    pathOf,

    /** The text of every file that can be summoned, by name. */
    otherFiles() {
      const others = this.files.filter(file => file !== this.file);
      return Object.fromEntries(others.map(({ name, code }) => [name, code]));
    },
    /** What the server needs to know about a file, and the files around it. */
    request(file) {
      const others = this.files.filter(
        other => other !== file && !other.isLibrary
      );
      return {
        raw_data: file.code,
        name: file.name,
        files: Object.fromEntries(others.map(({ name, code }) => [name, code]))
      };
    },
    /** Send a file to the server, to "compile", "check" or "format" it. */
    async ask(action, file = this.file) {
      try {
        const { data } = await this.axios.post(
          `/api/lexxer/${action}/`,
          this.request(file),
          // A request that is refused still explains why in its errors
          { validateStatus: status => [200, 400, 503].includes(status) }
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
      const { file } = this;
      // There is nothing to say about a file that nobody can change
      const isFine = !source.trim() || file.isLibrary;
      const { errors, warnings } = isFine
        ? { errors: [], warnings: [] }
        : await this.ask("check");
      // Too late, there is a newer check on its way
      if (file !== this.file || cm.getValue() !== source) return;
      this.errors = errors;
      this.warnings = warnings;
      show(
        cm,
        this.problems
          .filter(({ line, file: name }) => line && name === file.name)
          .map(problem => toAnnotation(cm, problem))
      );
    },
    async format() {
      if (this.formatting) return;
      const { file } = this;
      if (file.isLibrary)
        return this.tell(`${pathOf(file.name)} can't be changed`);
      const source = file.code;
      this.formatting = true;
      const { errors, data } = await this.ask("format");
      this.formatting = false;
      if (file !== this.file || file.code !== source) return;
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

    compile() {
      return this.press("");
    },
    run() {
      return this.press(" --compile --run");
    },
    /** A button does the same as a command, on an empty screen. */
    press(options) {
      if (this.compiling) return;
      this.stop();
      const main = this.fileToRun();
      const path = pathOf(main.name);
      const command = `myth ${/\s/.test(path) ? `"${path}"` : path}${options}`;
      this.lines = [{ kind: "typed", text: command }];
      this.isTyped = false;
      return this.build(main, { run: Boolean(options), compile: true });
    },
    /**
     * Compile on the server, and then maybe run it there. The terminal shows
     * the calls that do this, so keep those lines the same as the code: see
     * ask(), program.js, views.py and runs.py.
     * @param {object} main the file to start with
     * @param {object} options which of run, compile and wat to do. With compile
     *   it shows how, and without only what comes out
     */
    async build(main, options) {
      const willRun = Boolean(options.run);
      this.errors = [];
      this.warnings = [];
      this.tokens = [];
      this.wat = "";
      this.status = "compiling";
      this.willRun = willRun;
      this.shows = options;
      this.tab = TERMINAL;
      this.mainName = main.name;
      if (options.compile) {
        this.print([
          {
            kind: "command",
            text: `POST /api/lexxer/${willRun ? "run" : "compile"}/`,
            detail: "sends your text to the server"
          },
          {
            kind: "command",
            text: NODE,
            detail: `the server starts this, to compile ${
              willRun ? "and run " : ""
            }it`
          }
        ]);
      }
      if (!willRun) {
        const answer = await this.ask("compile", main);
        if (this.showCompiled(answer)) this.status = "compiled";
        return;
      }
      this.program = new Program({
        onCompiled: answer => {
          if (!this.showCompiled(answer)) return;
          this.status = "running";
        },
        onLines: this.print,
        onOffer: ({ saved }) => {
          this.keepSaved(saved);
          this.status = "waiting";
        },
        onEnd: result => {
          this.keepSaved(result.saved);
          this.finish(result);
        }
      });
      this.program.start({ ...this.request(main), saved: this.saved });
    },
    /** Show what the compiler did. @returns {boolean} whether it worked */
    showCompiled({ errors, warnings, data }) {
      this.errors = errors;
      this.warnings = warnings;
      if (data) {
        if (this.shows.compile) {
          this.print(data.steps.map(step => ({ kind: "step", ...step })));
        }
        this.tokens = Object.freeze(data.lexical);
        this.wat = data.wat || "";
        if (this.shows.wat && data.wat) {
          this.print([{ kind: "echo", text: data.wat }]);
        }
      }
      if (errors.length) this.showErrors(errors);
      return !errors.length;
    },
    fileToRun() {
      const files = { ...this.otherFiles(), [this.file.name]: this.code };
      const name = mainFile(this.file.name, files);
      return this.files.find(file => file.name === name);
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
      if (this.willRun) {
        const text = "Not run, because it didn't compile.";
        shown.push({ kind: "note", text });
      }
      this.print(shown);
    },
    print(lines) {
      this.lines = this.lines.concat(Object.freeze(lines)).slice(-MAX_LINES);
    },
    withLine({ file, line, message }) {
      if (!line) return message;
      const isMain = file === this.mainName;
      return `${isMain ? "Line" : `${pathOf(file)}, line`} ${line}: ${message}`;
    },
    finish({ type, message, file, line, char_line }) {
      this.status = type;
      if (type !== "failed") return;
      const error = { code: "runtime", file, line, char_line, message };
      this.errors = [error];
      this.print([{ ...error, kind: "error", text: this.withLine(error) }]);
    },
    answer(text) {
      this.status = "running";
      this.program.answer(text);
    },
    stop() {
      if (this.program) this.program.stop();
      if (this.running) this.status = "stopped";
    },
    /** Take over the files that a program made, changed or removed. */
    keepSaved(changed = {}) {
      const all = { ...this.saved, ...changed };
      this.saved = Object.fromEntries(
        Object.entries(all).filter(([, text]) => text !== null)
      );
    },

    // Commands in the terminal, see commands.mjs

    async type(line) {
      const [command, ...words] = wordsOf(line);
      const known = {
        myth: this.typeMyth,
        ls: this.typeList,
        cat: this.typeCat,
        clear: this.typeClear,
        help: () => this.printText(HELP)
      };
      this.isTyped = true;
      this.print([{ kind: "typed", text: line }]);
      if (Object.keys(known).includes(command)) await known[command](words);
      else
        this.printError(
          `There is no ${command} here. help shows what there is`
        );
    },
    async typeMyth(words) {
      const { path, options, problem } = readMyth(words);
      if (problem) return this.printError(problem);
      if (options.version) return this.printText(`Mythos ${version}`);
      if (options.help || !path) return this.printText(HELP);
      const file = this.files.find(({ name }) => pathOf(name) === path);
      if (!file) {
        const isClose = this.paths.includes(`${path}.myth`);
        const tip = isClose ? `. Did you mean ${path}.myth?` : "";
        return this.printError(
          `Can't read ${path}: there is no such file${tip}`
        );
      }
      if (options.trust) {
        const text = "--trust does nothing here, only on your own computer";
        this.print([{ kind: "note", text }]);
      }
      if (options.format && !file.isLibrary) {
        const { errors, data } = await this.ask("format", file);
        if (!errors.length && data.formatted !== file.code) {
          if (file === this.file) this.replaceSpacing(data.formatted);
          else this.replaceCode(file, data.formatted);
          this.printText(`${path}: formatted`);
        }
      }
      const isShown = options.compile || !(options.run || options.wat);
      return this.build(file, { ...options, compile: isShown });
    },
    typeList([word = ""]) {
      const folder = plainPath(word);
      const library = this.files.filter(({ isLibrary }) => isLibrary);
      const names =
        inFolder(folder, this.paths) ||
        inFolder(
          folder,
          library.map(({ name }) => pathOf(name))
        );
      if (names) this.printText(names.join("\n"));
      else this.printError(`There is no folder ${folder}`);
    },
    typeCat(words) {
      if (!words.length)
        return this.printError("Say which file, like: cat hello.myth");
      for (const path of words.map(plainPath)) {
        const file = this.files.find(({ name }) => pathOf(name) === path);
        const isSaved = Object.keys(this.saved).includes(path);
        if (file) this.printText(file.code.replace(/\n$/, ""));
        else if (isSaved) this.printText(this.saved[path].replace(/\n$/, ""));
        else this.printError(`There is no file ${path}`);
      }
    },
    typeClear() {
      this.lines = [];
      this.status = "done";
    },
    printText(text) {
      this.print([{ kind: "echo", text }]);
    },
    printError(text) {
      this.print([{ kind: "error", text }]);
    },

    // Files

    /** Put a file in front, in the editor and in the tabs. */
    show(file) {
      if (!this.docs.has(file.id)) {
        this.docs.set(file.id, new CodeMirror.Doc(file.code, "mythos"));
      }
      if (!this.openIds.includes(file.id)) this.openIds.push(file.id);
      this.activeId = file.id;
      const cm = this.editor;
      if (cm.getDoc() !== this.docs.get(file.id)) {
        cm.closeHint();
        hideParameters(cm);
        cm.swapDoc(this.docs.get(file.id));
        cm.setOption("readOnly", file.isLibrary);
        cm.setOption("placeholder", startingHelp(file.name));
        this.errors = [];
        this.warnings = [];
        cm.performLint();
      }
      cm.focus();
      this.showCursor();
    },
    addFile(name, code, copy) {
      const file = toFile(freeName(name, this.files), code, copy);
      this.files.push(file);
      this.show(file);
    },
    /** Open an example, or a program from another Map of name to text. */
    openExample(name, from = EXAMPLES) {
      const code = from.get(name);
      // What it summons has to be there too
      for (const other of summonedBy(code)) {
        if (!from.has(other)) continue;
        const own = this.files.find(file => file.name === other);
        if (!own) this.openExample(other, from);
        // It can be yours, or the one of an older version of this page
        else if (own.code !== from.get(other) && !own.isLibrary) {
          const path = pathOf(other);
          const question =
            `${pathOf(name)} needs the ${path} of the examples, but yours is ` +
            "different. Replace yours?";
          if (confirm(question)) this.replaceCode(own, from.get(other));
        }
      }
      const open = this.files.find(file => file.code === code);
      if (open) this.show(open);
      else this.addFile(name, code, code);
    },
    replaceCode(file, code) {
      file.code = code;
      const doc = this.docs.get(file.id);
      if (!doc) return;
      const cursor = doc.getCursor();
      doc.setValue(code);
      doc.setCursor(cursor);
    },
    openGuide(document, section = "") {
      this.guide = { document, section };
      this.tab = GUIDE;
      if (this.$refs.guide) this.$refs.guide.scroll();
    },
    openFromList(file) {
      this.show(file);
      // There it is in the way
      if (this.isNarrow) this.showFiles = false;
    },
    /** Take away the tab, the file stays in the project. */
    close(file) {
      const index = this.openIds.indexOf(file.id);
      this.openIds.splice(index, 1);
      if (file === this.file) {
        this.show(this.openFiles[index] || this.openFiles[index - 1]);
      }
    },
    downloadSaved() {
      const type = "text/plain;charset=utf-8";
      const [name] = this.shown.split("/").slice(-1);
      saveAs(new File([this.saved[this.shown]], name, { type }));
    },
    removeSaved() {
      const name = this.shown;
      if (!confirm(`Delete ${name}? It can't be brought back.`)) return;
      this.shown = "";
      this.keepSaved({ [name]: null });
    },
    /** Delete files, which can be all of those in a folder. */
    remove(files, folder = "") {
      const lost = files.filter(file => !hasCopy(file));
      const what = folder
        ? `${folder} and the ${files.length} files in it`
        : pathOf(files[0].name);
      const maybeLost =
        `Delete ${what.replace("the 1 files", "the file")}? That can't be ` +
        "brought back, so download what you want to keep first.";
      if ((folder || lost.length) && !confirm(maybeLost)) return;
      files.forEach(this.removeOne);
    },
    removeOne(file) {
      if (this.openIds.length > 1) {
        if (this.openIds.includes(file.id)) this.close(file);
      } else if (file === this.file) {
        const next = this.files.find(
          other => other !== file && !other.isLibrary
        );
        if (next) this.show(next);
        else this.addFile("Untitled");
        this.close(file);
      }
      this.files.splice(this.files.indexOf(file), 1);
      this.docs.delete(file.id);
    },
    open() {
      this.$refs.fileUpload.click();
    },
    async uploadFiles() {
      const files = [...this.$refs.fileUpload.files];
      // Forget the choice, so the same file can be opened again
      this.$refs.fileUpload.value = "";
      for (const file of files) {
        const text = await file.text();
        if (!file.name.endsWith(".myth")) {
          this.openText(file.name, text);
          continue;
        }
        const name = this.toName(file.name);
        const { code } = toFile("", text);
        const open = this.files.find(other => other.name === name);
        if (!open) {
          this.addFile(name, text, text);
          continue;
        }
        this.show(open);
        if (open.isLibrary || open.code === code) continue;
        if (confirm(`There already is a ${pathOf(name)} here. Replace it?`)) {
          this.editor.setValue(code);
          open.copy = code;
        }
      }
    },
    /** Any other file is there for programs to read, with std.files. */
    openText(fileName, text) {
      if (text.includes("\0") || text.length > MAX_SAVED) {
        return this.tell(`${fileName} is not a text file, or it is too big`);
      }
      // A program can only have files with a plain name
      const name =
        fileName
          .replace(/[^\p{L}\p{N}_ .()-]/gu, "_")
          .replace(/^[^\p{L}\p{N}_]+/u, "")
          .slice(-60) || "file.txt";
      const isNew = !(name in this.saved) || this.saved[name] === text;
      if (!isNew && !confirm(`There already is a ${name} here. Replace it?`)) {
        return;
      }
      this.keepSaved({ [name]: text });
      this.showFiles = true;
      this.tell(`Read it with std.files.read("${name}")`);
    },
    download() {
      const { file } = this;
      const type = "text/plain;charset=utf-8";
      const [name] = file.name.split(".").slice(-1);
      saveAs(new File([file.code], `${name}.myth`, { type }));
      file.copy = file.code;
    },
    /**
     * What someone typed, without what can't be in the name of a file. One in a
     * folder has a dot in its name, like SUMMON wants it.
     */
    toName(text) {
      return text
        .trim()
        .replace(/\.myth$/, "")
        .replace(/[~"#%&*:<>?{|}]+/g, "")
        .replace(/[\s.]*[/\\.][/\\\s.]*/g, ".")
        .replace(/^\.|\.$/g, "")
        .trim();
    },
    /** Ask for a new name for a file, or for the name of a new one. */
    askName(file, folder = "") {
      if (file && file.isLibrary)
        return this.tell(`${pathOf(file.name)} can't be changed`);
      this.renamed = file;
      this.renamedFolder = "";
      this.newName = file
        ? file.name.replace(/\./g, "/")
        : folder && `${folder}/`;
      this.showNaming = true;
    },
    askFolder(folder) {
      this.renamed = null;
      this.renamedFolder = this.newName = folder;
      this.showNaming = true;
    },
    filesIn(folder) {
      const isInside = ({ name }) => pathOf(name).startsWith(`${folder}/`);
      return this.files.filter(file => !file.isLibrary && isInside(file));
    },
    /** The name of a file after its folder, renamedFolder, gets another one. */
    nameIn(newFolder, { name }) {
      return newFolder + name.slice(this.renamedFolder.length);
    },
    /** Why a name can't be used, when another file than this one has it. */
    takenBy(name, file) {
      const same = this.files.find(other => other.name === name);
      if (!same || same === file) return "";
      return same.isLibrary
        ? `${pathOf(name)} is part of Mythos itself`
        : `There already is a ${pathOf(name)}`;
    },
    /** Someone dragged a file to a folder, "" is outside of all of them. */
    move(file, folder) {
      const [last] = file.name.split(".").slice(-1);
      const name = folder ? `${folder.replace(/\//g, ".")}.${last}` : last;
      const problem = this.takenBy(name, file);
      if (problem) this.tell(problem);
      else this.renameFiles([[file, name]]);
    },
    /** Give files another name, also where the others SUMMON them. */
    renameFiles(names) {
      const changed = new Set();
      for (const [file, name] of names) {
        for (const other of this.files) {
          const code = renameSummoned(other.code, file.name, name);
          if (other.isLibrary || code === other.code) continue;
          this.replaceCode(other, code);
          changed.add(other);
        }
        file.name = name;
      }
      if (changed.size) {
        const count = changed.size === 1 ? "1 file" : `${changed.size} files`;
        this.tell(`Changed the SUMMON in ${count} too`);
      }
      this.editor.performLint();
    },
    nameFile() {
      if (this.nameProblem) return;
      const name = this.toName(this.newName);
      this.showNaming = false;
      if (this.renamedFolder) {
        const files = this.filesIn(this.renamedFolder);
        this.renameFiles(files.map(file => [file, this.nameIn(name, file)]));
      } else if (this.renamed) this.renameFiles([[this.renamed, name]]);
      else this.addFile(name);
      // The dialog gives the focus back to the button that opened it
      this.$nextTick(() => this.editor.focus());
    },
    store() {
      clearTimeout(this.storing);
      const isKept = storeFiles(this.files, this.openIds, this.activeId);
      if (!isKept && !this.isWarned) {
        this.isWarned = true;
        this.tell("This browser can't keep your files. Download them");
      }
      return isKept;
    },
    saveChanges() {
      if (this.store()) this.tell("Saved in this browser");
    },
    /** This page is also open somewhere else and changed there: take it over. */
    takeOver({ key }) {
      if (key === SAVED) this.saved = recall(SAVED, {});
      if (key !== KEY) return;
      const { files } = loadFiles();
      const old = this.files;
      this.files = files.map(file => {
        const same = old.find(({ name }) => name === file.name);
        if (!same) return file;
        if (same.code !== file.code) this.replaceCode(same, file.code);
        return same;
      });
      const isThere = id => this.files.some(file => file.id === id);
      this.openIds = this.openIds.filter(isThere);
      if (!isThere(this.activeId)) {
        this.show(
          this.files.find(({ id }) => id === this.openIds[0]) || this.files[0]
        );
      }
    },
    toggleFiles() {
      this.showFiles = !this.showFiles;
      remember("show-files", this.showFiles);
    },
    moveResults() {
      this.isBottom = !this.isBottom;
      remember("results", this.isBottom ? "bottom" : "right");
    },

    // Moving around

    tell(notice) {
      this.notice = notice;
      this.showNotice = true;
    },
    locate({ file: name, line, char_line }) {
      if (!line) return;
      const file = this.files.find(other => other.name === name);
      if (!file) return; // renamed or deleted since then
      this.show(file);
      this.editor.setCursor({ line: line - 1, ch: char_line - 1 });
    },
    onCursor(cm) {
      this.showCursor();
      if (cm.hasFocus()) helpAtCursor(cm);
    },
    showCursor() {
      const { line, ch } = this.editor.getCursor();
      this.cursor = { line: line + 1, column: ch + 1 };
    },
    onKey(event) {
      const { code, key, ctrlKey, metaKey, shiftKey, altKey } = event;
      const actions = {
        s: this.saveChanges,
        o: this.open,
        r: this.run,
        Enter: this.run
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
    // The number behind Problems makes that tab wider, so move its line along
    "problems.length"() {
      this.$nextTick(() => this.$refs.tabs.callSlider());
    },
    files: {
      deep: true,
      handler() {
        clearTimeout(this.storing);
        this.storing = setTimeout(this.store, 300);
      }
    },
    saved(saved) {
      if (!remember(SAVED, saved)) {
        this.tell("This browser can't keep the files of your programs");
      }
    },
    openIds: "store",
    activeId: "store",
    tab(tab) {
      // A hidden terminal can't scroll
      if (tab === TERMINAL) this.$refs.terminal.showEnd();
      if (tab === GUIDE) this.isGuideOpened = true;
    },
    isStacked() {
      this.$refs.terminal.showEnd();
    }
  },
  created() {
    // A CodeMirror document for each file, with its own cursor and undo
    this.docs = new Map();
  },
  mounted() {
    window.addEventListener("keydown", this.onKey);
    window.addEventListener("pagehide", this.store);
    window.addEventListener("storage", this.takeOver);
    this.show(this.file);
  },
  beforeDestroy() {
    window.removeEventListener("keydown", this.onKey);
    window.removeEventListener("pagehide", this.store);
    window.removeEventListener("storage", this.takeOver);
    this.stop();
  }
};
