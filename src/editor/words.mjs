// The words of Mythos, and what to suggest while someone is typing

export const WORDS = {
  AND: "both are BLESSED",
  BESTOW: "give a value back from a QUEST",
  BLESSED: "yes, or true",
  CHEST: "your own type",
  CHOP: "end of a HEAD",
  CHRONO: "repeat while counting",
  CURSED: "no, or false",
  DAY: "step of a CHRONO",
  ECHO: "show a line",
  FATE: "BLESSED or CURSED",
  FUTURE: "where a CHRONO ends",
  GOLD: "whole number",
  HEAD: "one case of a HYDRA",
  HERMES: "repeat for every item",
  HYDRA: "choose between values",
  IN: "what HERMES goes through",
  NONE: "an empty CHEST",
  NOT: "the opposite",
  OFFER: "read an answer",
  OLYMPUS: "where the program starts",
  OR: "one of them is BLESSED",
  PANDORA: "a value that never changes",
  PAST: "where a CHRONO starts",
  PROPHECY: "repeat while BLESSED",
  QUEST: "a function",
  RETRIAL: "else if",
  REWARD: "type a QUEST gives back",
  SILVER: "number with decimals",
  SKIP: "go to the next round",
  SLAIN: "when no HEAD fits",
  SONG: "text",
  STOP: "leave the loop",
  TRIAL: "if",
  VERDICT: "else"
};

export const BUILTINS = {
  length: "size of a SONG or array",
  toGold: "change into GOLD",
  toSilver: "change into SILVER",
  toSong: "change into SONG"
};

const TYPES = ["GOLD", "SILVER", "SONG", "FATE"];
const STRING_OR_COMMENT = /"(?:[^"\\\n]|\\.)*"|\?\?.*/g;
const CHEST = /\bCHEST\s+(\w+)\s*\|<\|([^|]*)/g;

/** The names that a statement like GOLD a[2] = {1, 2}, b declares. */
function declaredBy(statement, types) {
  let flat = statement;
  let before;
  do {
    before = flat;
    flat = flat.replace(/\([^()]*\)|\[[^[\]]*\]|\{[^{}]*\}/g, "");
  } while (flat !== before);
  const [, type, names] =
    flat.match(/^\s*(?:PANDORA\s+)?(\w+)\s+(\w[^]*)$/) || [];
  if (!types.includes(type)) return [];
  return names.split(",").flatMap(name => name.match(/\w+/) || []);
}

/** Everything a program declares: {names: {name: detail}, fields: {...}} */
function declarations(source) {
  const chests = [...source.matchAll(CHEST)];
  const types = TYPES.concat(chests.map(([, name]) => name));
  const names = {};
  const fields = {};

  for (const [, chest, body] of chests) {
    names[chest] = "your CHEST";
    for (const statement of body.split(";")) {
      for (const name of declaredBy(statement, types)) {
        fields[name] = fields[name]
          ? `${fields[name]}, ${chest}`
          : `in ${chest}`;
      }
    }
  }

  const rest = source.replace(CHEST, " ");
  for (const statement of rest.split(/;|\|<\||\|>\||:/)) {
    for (const name of declaredBy(statement, types)) names[name] = "yours";
  }
  // Parameters and the names of loops
  const inside = new RegExp(`[(,]\\s*(?:${types.join("|")})\\s+(\\w+)`, "g");
  for (const [, name] of rest.matchAll(inside)) names[name] = "yours";
  for (const [, name] of rest.matchAll(/\bQUEST\s+(\w+)/g)) {
    names[name] = "your QUEST";
  }
  return { names, fields, types };
}

/**
 * What could the word at the cursor become?
 * @param {string} before the program up to the cursor
 * @param {string} after the rest of it
 * @returns {{typed: string, options: {text: string, detail: string}[]}}
 */
export function suggest(before, after) {
  const typed = before.match(/\w*$/)[0];
  const nothing = { typed, options: [] };
  const line = before
    .slice(before.lastIndexOf("\n") + 1, before.length - typed.length)
    .replace(STRING_OR_COMMENT, match => (match[0] === '"' ? '""' : "??"));
  const inText = line.replace(/""/g, "").includes('"');
  if (inText || line.includes("??") || /^\d/.test(typed)) return nothing;

  // Leave out the word itself, it isn't finished yet
  const { names, fields, types } = declarations(
    `${before.slice(0, before.length - typed.length)} ${after.replace(
      /^\w*/,
      ""
    )}`.replace(STRING_OR_COMMENT, match => (match[0] === '"' ? '""' : ""))
  );

  const start = line.trimEnd();
  let words;
  if (start.endsWith(".")) {
    if (/(?:^|\W)\d+\.$/.test(start)) return nothing;
    words = fields;
  } else if (
    // Someone is making up a new name here
    new RegExp(`\\b(?:${types.join("|")}|CHEST|QUEST)$`).test(start) ||
    !typed
  ) {
    return nothing;
  } else {
    words = { ...BUILTINS, ...names, ...WORDS };
  }

  const options = Object.entries(words)
    .filter(([word]) => word.toLowerCase().startsWith(typed.toLowerCase()))
    .map(([text, detail]) => ({ text, detail }));
  // The ones with the same capitals first, then from A to Z
  const rank = ({ text }) => (text.startsWith(typed) ? 0 : 1);
  options.sort((a, b) => rank(a) - rank(b) || (a.text < b.text ? -1 : 1));
  if (options.length === 1 && options[0].text === typed) return nothing;
  return { typed, options };
}
