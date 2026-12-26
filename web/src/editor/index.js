// Teaches CodeMirror about Mythos: colors, suggestions and underlined mistakes
import { CodeMirror } from "vue-codemirror";

import "codemirror/addon/mode/simple";
import "codemirror/addon/edit/matchbrackets";
import "codemirror/addon/edit/closebrackets";
import "codemirror/addon/selection/active-line";
import "codemirror/addon/display/fullscreen";
import "codemirror/addon/display/placeholder";
import "codemirror/addon/search/searchcursor";
import "codemirror/addon/search/search";
import "codemirror/addon/scroll/simplescrollbars";
import "codemirror/addon/comment/comment";
import "codemirror/addon/hint/show-hint";
import "codemirror/addon/lint/lint";

import "codemirror/lib/codemirror.css";
import "codemirror/theme/mbo.css";
import "codemirror/addon/display/fullscreen.css";
import "codemirror/addon/scroll/simplescrollbars.css";
import "codemirror/addon/hint/show-hint.css";
import "codemirror/addon/lint/lint.css";
import "./editor.css";

import { WORDS, lineForSummon, parameterHelp, suggest } from "./words.mjs";

const ATOMS = ["BLESSED", "CURSED", "NONE"];
const KEYWORDS = Object.keys(WORDS).filter(word => !ATOMS.includes(word));

CodeMirror.defineSimpleMode("mythos", {
  start: [
    { regex: /"(?:[^\\]|\\.)*?(?:"|$)/, token: "string" },
    { regex: /(QUEST)(\s+)([a-z_0-9A-Z$][\w$]*)/, token: "variable-2" },
    { regex: new RegExp(`(?:${KEYWORDS.join("|")})\\b`), token: "keyword" },
    { regex: new RegExp(`(?:${ATOMS.join("|")})\\b`), token: "atom" },
    { regex: /[-]?(?:\d+\.?\d*)/i, token: "number" },
    { regex: /\?\?.*/, token: "comment" },
    { regex: /\?\*/, token: "comment", next: "comment" },
    { regex: /[-+/*%^=<>!]+/, token: "operator" },
    { regex: /[a-z_0-9A-Z$]+[\w$]*/, token: "variable" }
  ],
  comment: [
    { regex: /.*?\*\?/, token: "comment", next: "start" },
    { regex: /.*/, token: "comment" }
  ],
  meta: { dontIndentStates: ["comment"], lineComment: "??" }
});

// Gives the other files, by name, for the names that SUMMON brings in
CodeMirror.defineOption("otherFiles", () => ({}));

/** The program before and after the cursor, and the other files. */
function around(cm) {
  const cursor = cm.getCursor();
  return [
    cm.getRange(CodeMirror.Pos(0, 0), cursor),
    cm.getRange(cursor, CodeMirror.Pos(cm.lastLine())),
    cm.getOption("otherFiles")()
  ];
}

function drawHint(element, _, { text, detail }) {
  const description = document.createElement("span");
  description.className = "mythos-hint-detail";
  description.textContent = detail;
  element.append(text, description);
}

function hint(cm) {
  const to = cm.getCursor();
  const { typed, options } = suggest(...around(cm));
  return {
    list: options.map(option => ({
      ...option,
      render: drawHint,
      hint: option.summon && pickAndSummon
    })),
    from: CodeMirror.Pos(to.line, to.ch - typed.length),
    to
  };
}

/** Pick something from a file that isn't summoned yet. */
function pickAndSummon(cm, { from, to }, { text, summon }) {
  cm.operation(() => {
    cm.replaceRange(text, from, to, "complete");
    const top = CodeMirror.Pos(lineForSummon(cm.getValue()), 0);
    cm.replaceRange(`SUMMON "${summon}";\n`, top, top, "complete");
  });
}

/** Enter picks a word, unless it was already typed in full. */
function pickOrGoOn(cm, handle) {
  const { list, from, to } = handle.data;
  const chosen = document.querySelector(".CodeMirror-hint-active");
  const { text, summon } = (chosen && list[chosen.hintId]) || {};
  if (text === cm.getRange(from, to) && !summon) {
    handle.close();
    return CodeMirror.Pass;
  }
  handle.pick();
}

export function showSuggestions(cm) {
  cm.showHint({
    hint,
    completeSingle: false,
    extraKeys: { Enter: pickOrGoOn }
  });
}

/** Suggest words as soon as someone types a letter, or the . of a CHEST. */
export function suggestWhileTyping(cm, { origin, text }) {
  if (cm.state.completionActive || origin !== "+input") return;
  if (text.length === 1 && /[A-Za-z_.]$/.test(text[0])) showSuggestions(cm);
}

/**
 * Tell what goes between the ( ) around the cursor. It appears where a value is
 * still missing, and stays until the cursor leaves the ( ).
 */
export function showParameters(cm, always = false) {
  const [before, after, files] = around(cm);
  const { state } = cm;
  const isMissing =
    /[(,]\s*$/.test(before) && /^[ \t]*(?:[),;\n]|$)/.test(after);
  const help =
    always || isMissing || state.parameters
      ? parameterHelp(before, after, files)
      : null;
  if (!help) {
    hideParameters(cm);
    return;
  }
  if (!state.parameters) {
    state.parameters = document.createElement("div");
    state.parameters.className = "mythos-parameters";
    state.parameters.setAttribute("role", "status");
    document.body.append(state.parameters);
  }
  drawParameters(state.parameters, help);

  const cursor = cm.getCursor();
  const start = cm.posFromIndex(help.start);
  const { left, top } = cm.charCoords(
    start.line === cursor.line ? start : cursor,
    "window"
  );
  const box = cm.getWrapperElement().getBoundingClientRect();
  if (top < box.top || top > box.bottom) return hideParameters(cm);
  const { offsetWidth, offsetHeight, style } = state.parameters;
  const room = window.innerWidth - offsetWidth - 8;
  style.left = `${Math.max(8, Math.min(Math.max(left, box.left), room))}px`;
  style.top = `${top - offsetHeight - 4}px`;
}

export function hideParameters(cm) {
  if (cm.state.parameters) cm.state.parameters.remove();
  cm.state.parameters = null;
}

function drawParameters(element, { name, parameters, active, detail }) {
  const code = document.createElement("code");
  code.append(`${name}(`);
  parameters.forEach((parameter, index) => {
    const part = document.createElement(index === active ? "b" : "span");
    part.textContent = parameter;
    code.append(index ? ", " : "", part);
  });
  code.append(")");
  const text = document.createElement("div");
  text.textContent = parameters.length ? detail : detail || "Takes no values.";
  element.replaceChildren(code, text);
}

/** Help with what is missing at the cursor: a value, or the name of a file. */
export function helpAtCursor(cm) {
  showParameters(cm);
  const { line, ch } = cm.getCursor();
  const text = cm.getLine(line);
  if (
    !cm.state.completionActive &&
    /^\s*SUMMON\s+"$/.test(text.slice(0, ch)) &&
    text[ch] === '"'
  ) {
    showSuggestions(cm);
  }
}

/** Turn an error or warning of the compiler into an underlined word. */
export function toAnnotation(cm, { code, line, char_line, message }) {
  const row = Math.min(Math.max(line - 1, 0), cm.lastLine());
  const text = cm.getLine(row);
  // Something can be missing after the last character
  const start = Math.max(Math.min(char_line - 1, text.length - 1), 0);
  const [word] = text.slice(start).match(/^(?:\w+|"[^"]*"?|.)?/);
  return {
    from: CodeMirror.Pos(row, start),
    to: CodeMirror.Pos(row, start + word.length),
    severity: code === "warning" ? "warning" : "error",
    message
  };
}
