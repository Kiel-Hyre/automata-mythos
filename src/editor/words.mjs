// The words of Mythos, and the help that shows while someone is typing.
// Everything here works on plain text, so it needs no page and no server.

export const WORDS = {
  AND: "both are BLESSED",
  AS: "a short name for that file",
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
  GEMINI: "a full copy",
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
  ORACLE: "tells the type of a value",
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
  SUMMON: "use another file",
  TRIAL: "if",
  VERDICT: "else"
};

// The part of basics.myth that is built into the compiler
export const NATIVE = {
  MEASURE: {
    parameters: ["SONG or array"],
    detail: "How many characters or items it has."
  },
  LEAST: {
    parameters: ["number a", "number b"],
    detail: "The smallest of two numbers."
  },
  GREATEST: {
    parameters: ["number a", "number b"],
    detail: "The biggest of two numbers."
  },
  ABSOLUTE: {
    parameters: ["number"],
    detail: "The number without its minus sign."
  }
};

// What goes between the ( ) of each word that has them
export const PARENTHESES = {
  ECHO: ["what to show", "Leave it empty to show an empty line."],
  OFFER: ["name of a variable", "The answer someone types goes in there."],
  TRIAL: ["condition", "Runs the block when the condition is BLESSED."],
  RETRIAL: ["condition", "Tried when everything above it was CURSED."],
  PROPHECY: ["condition", "Repeats as long as the condition is BLESSED."],
  HYDRA: ["value", "Each HEAD has a value to compare it with."],
  HEAD: ["value", "Runs when HYDRA has this value. End it with CHOP."],
  CHRONO: [
    "GOLD i PAST start FUTURE end DAY step",
    "Counts from start to end, both included. DAY is 1 when you leave it out."
  ],
  HERMES: ["type name IN list", "Goes through an array or a SONG."],
  GOLD: ["SONG or number", "Changes it into a whole number."],
  SILVER: ["SONG or number", "Changes it into a number with decimals."],
  SONG: ["any value", "Changes it into text."],
  FATE: ["SONG", "Changes the text BLESSED or CURSED into a FATE."],
  GEMINI: [
    "CHEST or array",
    "Makes a full copy of it, with everything inside."
  ],
  ORACLE: ["any value", 'Its type as a SONG, like "GOLD".']
};

const TYPES = ["GOLD", "SILVER", "SONG", "FATE"];
const STRING_OR_COMMENT = /"(?:[^"\\\n]|\\.)*"?|\?\*[^]*?(?:\*\?|$)|\?\?.*/g;
const CHEST = /\bCHEST\s+(\w+)\s*\|<\|([^|]*)(?:\|>\|)?/g;
const SUMMON = /\bSUMMON\s+"([^"\n]*)"(?:\s+AS\s+(\w+))?/g;
// A parameter that is a QUEST has its own ( ) in there
const QUEST = /((?:^[ \t]*(?:\?\?.*|\?\*[^]*?\*\?[ \t]*)\n)*)[ \t]*\bQUEST\s+(\w+)\s*(?:<[^<>|;]*>\s*)?\(((?:[^()]|\([^()]*\))*)\)/gm;
const PARAMETER = /(?:[^(),]|\([^()]*\))+/g;
// QUEST yow = x; but not QUEST yow = x(1);
// The names between the < > of QUEST show<T>(T x), which can be any type
const GENERICS = /\bQUEST\s+\w+\s*<([\w\s,]*)>\s*\(/g;
const KEPT = /\bQUEST\s+(\w+)\s*=\s*(\w+(?:\.\w+)*)\s*(?=[;,])/g;

const all = (pattern, text) => [...text.matchAll(pattern)];

/** An object without anything in it, so that a name can also be "constructor". */
const empty = () => Object.create(null);
const has = (object, key) => Object.prototype.hasOwnProperty.call(object, key);

/** Same length, but nothing in strings and comments looks like code. */
const mask = source =>
  source.replace(STRING_OR_COMMENT, match => match.replace(/[^\n]/g, " "));

const withoutComments = source =>
  source.replace(STRING_OR_COMMENT, match => (match[0] === '"' ? match : " "));

/** monsters.sea is the file monsters/sea.myth */
export const pathOf = name => `${name.replace(/\./g, "/")}.myth`;

const toName = text => text.replace(/\.myth$/, "").replace(/[/\\]+/g, ".");

/**
 * Every SUMMON of a program, and what goes before the dot: the a of a.hit, or
 * the whole name of a file in a folder, like the std.files of std.files.read.
 */
const summonsIn = source =>
  all(SUMMON, withoutComments(source)).map(([, text, short]) => {
    const name = toName(text);
    return { name, alias: short || (name.includes(".") ? name : undefined) };
  });

/** The names of the files that a program asks for. */
export const summonedBy = source => summonsIn(source).map(({ name }) => name);

/**
 * A program after a file that it summons got another name. In a folder the
 * whole name is in front of everything from that file, so that changes too:
 * tools.dice.roll(2) becomes games.dice.roll(2).
 */
export function renameSummoned(source, from, to) {
  const summons = summonsIn(source).filter(({ name }) => name === from);
  if (!summons.length) return source;
  const isWhole = summons.some(({ alias }) => alias === from);
  const start = to.includes(".") ? `${to}.` : "";
  const parts = new RegExp(
    [
      '(\\bSUMMON\\s+)"([^"\\n]*)"',
      STRING_OR_COMMENT.source,
      `(?<![\\w.])${from.replace(/\./g, "\\.")}\\.(?=\\w)`
    ].join("|"),
    "g"
  );
  return source.replace(parts, (match, summon, text) => {
    if (summon) return toName(text) === from ? `${summon}"${to}"` : match;
    return isWhole && match === `${from}.` ? start : match;
  });
}

export const hasOlympus = source => /\bOLYMPUS\b/.test(mask(source));

/**
 * Which file does Run start with? The one in front, or when that one has no
 * OLYMPUS a file that has one and uses it.
 * @param {string} front the name of the file in front
 * @param {Object<string, string>} files the text of all files by name
 */
export function mainFile(front, files) {
  if (hasOlympus(files[front])) return front;
  const uses = (name, seen = new Set()) =>
    summonedBy(files[name]).some(other => {
      if (other === front) return true;
      if (!has(files, other) || seen.has(other)) return false;
      return uses(other, seen.add(other));
    });
  const main = Object.keys(files).find(
    name => hasOlympus(files[name]) && uses(name)
  );
  return main ?? front;
}

/** Replace until there is nothing left to replace, for brackets in brackets. */
function replaceAll(text, pattern, replacement) {
  const next = text.replace(pattern, replacement);
  return next === text ? text : replaceAll(next, pattern, replacement);
}

/** QUEST add instead of QUEST<GOLD> add, because the name is what matters. */
const withoutGives = code => replaceAll(code, /\bQUEST\s*<[^<>;|]*>/g, "QUEST");

/** Without anything between brackets. */
const flatten = code =>
  replaceAll(code, /\([^()]*\)|\[[^[\]]*\]|\{[^{}]*\}/g, "");

/** The names that a statement like GOLD a[2] = {1, 2}, b declares. */
function declaredBy(statement, types) {
  const [, type, names] =
    flatten(statement).match(
      /^\s*(?:PANDORA\s+)?(\w+(?:\.\w+)*)\s+(\w[^]*)$/
    ) || [];
  if (!types.includes(type)) return [];
  return names.split(",").flatMap(name => name.match(/\w+/) || []);
}

const parametersIn = inside =>
  all(PARAMETER, inside)
    .map(([parameter]) => parameter.trim().replace(/\s+/g, " "))
    .filter(Boolean);

/** Every QUEST: {name: {parameters, detail}}. The comment above it is its detail. */
function questsIn(source) {
  const quests = empty();
  const code = mask(source);
  for (const { 0: match, 1: comment, 2: name, 3: inside, index } of all(
    QUEST,
    source
  )) {
    // Not one that is only mentioned in a comment
    if (code.indexOf("QUEST", index) >= index + match.length) continue;
    const parameters = parametersIn(inside);
    for (const parameter of parameters) {
      // One that is a QUEST can be called too
      const [, held, its] =
        withoutGives(parameter).match(/^QUEST (\w+) ?\(([^()]*)\)/) || [];
      if (held && !quests[held]) {
        quests[held] = { parameters: parametersIn(its), detail: "" };
      }
    }
    quests[name] = {
      parameters,
      // Only the last one, when there is something in ?* *? above it
      detail: comment
        .slice(Math.max(0, comment.lastIndexOf("?*")))
        .split("\n")
        .map(line => line.replace(/^\s*(?:\?[?*])?\s*|\s*\*\?\s*$/g, ""))
        .join(" ")
        .trim()
    };
  }
  return quests;
}

/** What one file declares outside its OLYMPUS, or everything in it. */
function declarationsIn(source, outsideOnly, knownTypes = []) {
  let code = withoutGives(mask(source));
  if (outsideOnly) code = code.split(/\bOLYMPUS\b/)[0];
  const chests = all(CHEST, code);
  const own = chests.map(([, name]) => name);
  const generics = all(GENERICS, code).flatMap(([, inside]) =>
    inside.split(",").map(name => name.trim())
  );
  const types = [...TYPES, "QUEST", ...own, ...knownTypes, ...generics];
  const names = empty();
  const fields = empty();

  for (const [, chest, body] of chests) {
    names[chest] = "CHEST";
    for (const statement of body.split(";")) {
      for (const name of declaredBy(statement, types)) {
        fields[name] = fields[name]
          ? `${fields[name]}, ${chest}`
          : `in ${chest}`;
      }
    }
  }

  let rest = code.replace(CHEST, " ");
  if (outsideOnly) {
    // Leave out what is inside the blocks of each QUEST
    let depth = 0;
    rest = rest
      .split(/(\|<\||\|>\|)/)
      .filter(part => {
        if (part === "|<|") depth += 1;
        else if (part === "|>|") depth -= 1;
        else return depth === 0;
        return true;
      })
      .join("");
  }
  for (const statement of rest.split(/;|\|<\||\|>\||:/)) {
    for (const name of declaredBy(statement, types)) names[name] = "variable";
  }
  if (!outsideOnly) {
    // Parameters and the names of loops, not those of a QUEST in a parameter
    const inside = new RegExp(`[(,]\\s*(?:${types.join("|")})\\s+(\\w+)`, "g");
    const flat = replaceAll(
      rest,
      /([(,]\s*QUEST\s+\w+|\bREWARD\s+QUEST)\s*\([^()]*\)/g,
      "$1"
    );
    for (const [, name] of all(inside, flat)) names[name] = "variable";
    for (const name of generics) names[name] = "type";
  }
  const outside = outsideOnly ? flatten(rest) : rest;
  for (const [, name] of all(/\bQUEST\s+(\w+)/g, outside)) {
    names[name] = "QUEST";
  }
  return { names, fields, types: outsideOnly ? own : [...own, ...generics] };
}

/** Add the QUESTs that a variable or a field holds: QUEST<GOLD> yow = x; */
function addKept(source, found) {
  const code = withoutGives(mask(source));
  const add = (part, quests) => {
    for (const [, name, other] of all(KEPT, part)) {
      const kept = found.quests[other];
      if (kept) quests[name] = kept;
    }
  };
  add(code.replace(CHEST, " "), found.quests);
  for (const [, , body] of all(CHEST, code)) add(body, found.fieldQuests);
}

/** What other files get from this one. */
function offeredBy(name, files) {
  const offered = declarationsIn(files[name], true);
  offered.quests = questsIn(files[name]);
  if (name.startsWith("std.")) {
    // What has no ?? comment there is only for the file itself
    const lines = all(/^\?\?.*\n(\w.*)/gm, files[name]).map(([, line]) => line);
    for (const word of Object.keys(offered.names)) {
      if (lines.some(line => new RegExp(`\\b${word}\\b`).test(line))) continue;
      delete offered.names[word];
      delete offered.quests[word];
    }
  }
  offered.fieldQuests = empty();
  addKept(files[name], offered);
  if (name === "basics") {
    Object.assign(offered.quests, NATIVE);
    for (const word of Object.keys(NATIVE)) offered.names[word] = "QUEST";
  }
  return offered;
}

/** Everything a program can use, with what it gets from other files. */
function everythingIn(source, files) {
  const found = {
    names: empty(),
    fields: empty(),
    quests: empty(), // also those behind a short name, like a.hit
    fieldQuests: empty(),
    aliases: empty(), // the names behind each short name
    types: [...TYPES]
  };
  for (const name of Object.keys(files)) {
    const [folder, ...others] = name.split(".");
    if (others.length) found.names[folder] = "folder with files to SUMMON";
  }
  for (const { name, alias } of summonsIn(source)) {
    if (!has(files, name)) continue;
    const { names, fields, types, quests, fieldQuests } = offeredBy(
      name,
      files
    );
    const start = alias ? `${alias}.` : "";
    const target = alias ? (found.aliases[alias] = empty()) : found.names;
    if (alias && alias !== name)
      found.names[alias] = `short for ${pathOf(name)}`;
    for (const [word, kind] of Object.entries(names)) {
      target[word] = `${kind} in ${name}`;
    }
    for (const [word, quest] of Object.entries(quests)) {
      found.quests[start + word] = quest;
    }
    Object.assign(found.fields, fields);
    Object.assign(found.fieldQuests, fieldQuests);
    found.types.push(...types.map(type => start + type));
  }
  const { names, fields, types } = declarationsIn(source, false, found.types);
  for (const [word, kind] of Object.entries(names)) {
    found.names[word] = `your ${kind}`;
  }
  Object.assign(found.fields, fields);
  Object.assign(found.quests, questsIn(source));
  addKept(source, found);
  found.types.push(...types);
  return found;
}

/** Files that could be summoned as well: not a program, and not in a circle. */
function notSummoned(source, files) {
  const already = summonedBy(source);
  // The file with the cursor isn't in files, so what needs it doesn't fit
  const fits = (name, seen = []) =>
    has(files, name) &&
    !seen.includes(name) &&
    summonedBy(files[name]).every(other => fits(other, [...seen, name]));
  return Object.keys(files).filter(
    name => !already.includes(name) && !hasOlympus(files[name]) && fits(name)
  );
}

/** What is in those files. Picking one of these also writes the SUMMON. */
function fromOtherFiles(typed, source, files, known) {
  return notSummoned(source, files).flatMap(summon => {
    const { names } = offeredBy(summon, files);
    return Object.keys(names)
      .filter(text => !(text in known))
      .filter(text => text.toLowerCase().startsWith(typed.toLowerCase()))
      .sort()
      .map(text => ({
        text: summon.includes(".") ? `${summon}.${text}` : text,
        detail: `adds SUMMON "${summon}"`,
        summon
      }));
  });
}

/** What can come after std. or std.files. */
function behindDot(path, typed, source, files, aliases) {
  if (aliases[path]) return startingWith(typed, aliases[path]);
  const inside = Object.keys(files).filter(name => name.startsWith(`${path}.`));
  if (inside.length) {
    const next = name => name.slice(path.length + 1).split(".")[0];
    return startingWith(
      typed,
      Object.fromEntries(inside.map(name => [next(name), pathOf(name)]))
    );
  }
  // In a folder, but there is no SUMMON for it yet
  if (path.includes(".") && notSummoned(source, files).includes(path)) {
    return startingWith(typed, offeredBy(path, files).names).map(option => ({
      ...option,
      detail: `adds SUMMON "${path}"`,
      summon: path
    }));
  }
  return null;
}

/** The line where one more SUMMON goes: below the others, or at the top. */
export function lineForSummon(source) {
  const lines = source.split(/\bOLYMPUS\b/)[0].split("\n");
  return lines.map(line => /^\s*SUMMON\b/.test(line)).lastIndexOf(true) + 1;
}

/** The ones that start with what was typed, the same capitals first. */
function startingWith(typed, words) {
  const rank = ({ text }) => (text.startsWith(typed) ? 0 : 1);
  const options = Object.entries(words)
    .filter(([word]) => word.toLowerCase().startsWith(typed.toLowerCase()))
    .map(([text, detail]) => ({ text, detail }))
    .sort((a, b) => rank(a) - rank(b) || (a.text < b.text ? -1 : 1));
  return options.length === 1 && options[0].text === typed ? [] : options;
}

/**
 * What could the word at the cursor become?
 * @param {string} before the program up to the cursor
 * @param {string} after the rest of it
 * @param {Object<string, string>} files the text of the other files by name
 * @returns {{typed: string, options: {text: string, detail: string, summon?: string}[]}}
 */
export function suggest(before, after, files = {}) {
  const line = before.slice(before.lastIndexOf("\n") + 1);
  const [, file] = line.match(/^\s*SUMMON\s+"([^"]*)$/) || [];
  if (file !== undefined) {
    const names = Object.keys(files).map(name => [name, pathOf(name)]);
    return {
      typed: file,
      options: startingWith(file, Object.fromEntries(names))
    };
  }

  const typed = before.match(/\w*$/)[0];
  const nothing = { typed, options: [] };
  const start = before.slice(0, before.length - typed.length);
  if (/^\d/.test(typed) || inText(before)) return nothing;

  // Leave out the word itself, it isn't finished yet
  const source = `${start} ${after.replace(/^\w*/, "")}`;
  const { names, fields, types, aliases } = everythingIn(source, files);
  const code = mask(line.slice(0, line.length - typed.length)).trimEnd();
  if (code.endsWith(".")) {
    const isNumber = /(?:^|\W)\d+\.$/.test(code);
    if (isNumber) return nothing;
    const [, path = ""] =
      code.match(/(?:^|[^\w.])(\w+(?:\s*\.\s*\w+)*)\s*\.$/) || [];
    const options =
      behindDot(path.replace(/\s/g, ""), typed, source, files, aliases) ||
      startingWith(typed, fields);
    return { typed, options };
  }
  // Someone is making up a new name here
  const isNew = new RegExp(`\\b(?:${types.join("|")}|CHEST|QUEST|AS)$`).test(
    withoutGives(code)
  );
  if (isNew || !typed) return nothing;
  const known = { ...names, ...WORDS };
  return {
    typed,
    options: [
      ...startingWith(typed, known),
      ...fromOtherFiles(typed, source, files, known)
    ]
  };
}

/** Is the end of this inside a string or a comment? */
function inText(before) {
  const last = all(STRING_OR_COMMENT, before).pop();
  if (!last || last.index + last[0].length < before.length) return false;
  return !/^(?:"(?:[^"\\]|\\.)*"|\?\*[^]*\*\?)$/.test(last[0]);
}

/**
 * Which ( is the cursor in, and what goes there?
 * @returns {?{name: string, parameters: string[], active: number,
 *   detail: string, start: number}} start is where the name begins
 */
export function parameterHelp(before, after, files = {}) {
  const code = mask(before);
  let depth = 0;
  let active = 0;
  let open = code.length - 1;
  for (; open >= 0; open--) {
    const character = code[open];
    if (")]}".includes(character)) depth += 1;
    else if ("([{".includes(character)) {
      if (depth === 0) break;
      depth -= 1;
    } else if (character === "," && depth === 0) active += 1;
    // Never past the end of the statement
    else if (character === ";" || character === "|") return null;
  }
  if (open < 0 || code[open] !== "(") return null;
  const [, isDeclared, base, name] =
    withoutGives(code.slice(0, open)).match(
      /(QUEST\s+)?(?:(\w+(?:\s*\.\s*\w+)*)\s*\.\s*)?(\w+)\s*$/
    ) || [];
  if (!name || isDeclared) return null;
  const start = code.slice(0, open).lastIndexOf(name);

  if (!base && has(PARENTHESES, name)) {
    const [parameter, detail] = PARENTHESES[name];
    return { name, parameters: [parameter], active: 0, detail, start };
  }
  const { quests, fieldQuests } = everythingIn(`${before} ${after}`, files);
  const quest = base
    ? quests[`${base.replace(/\s/g, "")}.${name}`] || fieldQuests[name]
    : quests[name];
  return quest ? { name, ...quest, active, start } : null;
}
