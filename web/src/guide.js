// The documents of docs/, cut into text and programs for the Guide tab
import { marked } from "marked";

import { hasOlympus } from "@/editor/words.mjs";

const read = require.context(
  "../../docs",
  false,
  /(tutorial|language|editor|compiler)\.md$/
);

const PREFIX = "guide-"; // so that a heading can't have the id of something else

export const headingId = section => PREFIX + section;

/**
 * @param {string} name of the document
 * @returns {{html: string}[] | {code: string, name: string, program: string}[]}
 *   its parts in order. name and program are for opening it in the editor, and
 *   are null when it is only a piece of a program.
 */
export function readDocument(name) {
  const options = { ...marked.defaults, headerPrefix: PREFIX };
  const parts = [];
  let heading = "";
  let last = null;
  for (const token of marked.lexer(read(`./${name}.md`))) {
    if (token.type === "heading") heading = token.text;
    if (token.type === "code" && token.lang === "mythos") {
      last = null;
      parts.push({ code: token.text, ...toProgram(token.text, heading) });
    } else {
      if (!last) parts.push((last = { html: "" }));
      last.html += marked.parser([token], options);
    }
  }
  return parts;
}

/** What the editor gets for a program or a piece of one. */
function toProgram(code, heading) {
  // The first line can say which file this is: ?? party.myth
  const [comment, file] = code.match(/^\?\? ([\w/]+)\.myth\n/) || [""];
  const text = code.slice(comment.length) + "\n";
  if (file) return { name: file.replace(/\//g, "."), program: text };

  const name = heading
    .toLowerCase()
    .replace(/[^a-z]+/g, " ")
    .trim()
    .replace(/ /g, "_");
  if (hasOlympus(code)) return { name, program: text };
  // These can't be inside another block
  if (/^(?:QUEST|CHEST)\b/m.test(code)) return { name: null, program: null };
  const inside = code.replace(/^(?=.)/gm, "  ");
  return { name, program: `OLYMPUS |<|\n${inside}\n|>|\n` };
}
