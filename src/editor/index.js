// Teaches CodeMirror about Mythos: colors, suggestions and underlined mistakes
import { CodeMirror } from "vue-codemirror";

import "codemirror/addon/mode/simple";
import "codemirror/addon/edit/matchbrackets";
import "codemirror/addon/edit/closebrackets";
import "codemirror/addon/selection/active-line";
import "codemirror/addon/display/fullscreen";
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

import { WORDS, suggest } from "./words.mjs";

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
    { regex: /[-+/*%^=<>!]+/, token: "operator" },
    { regex: /[a-z_0-9A-Z$]+[\w$]*/, token: "variable" }
  ],
  comment: [{ regex: /.*/, token: "comment" }],
  meta: { dontIndentStates: ["comment"], lineComment: "??" }
});

function drawHint(element, _, { text, detail }) {
  const description = document.createElement("span");
  description.className = "mythos-hint-detail";
  description.textContent = detail;
  element.append(text, description);
}

function hint(cm) {
  const to = cm.getCursor();
  const end = CodeMirror.Pos(cm.lastLine());
  const { typed, options } = suggest(
    cm.getRange(CodeMirror.Pos(0, 0), to),
    cm.getRange(to, end)
  );
  return {
    list: options.map(option => ({ ...option, render: drawHint })),
    from: CodeMirror.Pos(to.line, to.ch - typed.length),
    to
  };
}

/** Enter picks a word, unless it was already typed in full. */
function pickOrGoOn(cm, handle) {
  const { list, from, to } = handle.data;
  const chosen = document.querySelector(".CodeMirror-hint-active");
  const word = chosen && list[chosen.hintId] && list[chosen.hintId].text;
  if (word === cm.getRange(from, to)) {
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
