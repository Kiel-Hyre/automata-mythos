// What someone can type in the terminal of the page. The myth command is the
// same as the one on your own computer, see myth/cli.mjs.

export const HELP = `myth hello.myth                  compile it, and show the steps
myth hello.myth --run            compile and run it, and only show what it shows
myth hello.myth --compile --run  both
  --format                       tidy the spacing of the file first
  --wat                          show the WebAssembly that it compiles to
  --version                      show which Mythos this is
ls                               your files. ls tools has those in that folder
cat hello.myth                   what is in a file
clear                            empty this screen

Tab fills in the rest of a name, and the up arrow brings back what you typed.
Ctrl+C stops a program.`;

const COMMANDS = ["myth", "ls", "cat", "clear", "help"];
const OPTIONS = ["run", "compile", "format", "wat", "trust", "version", "help"];

/** The words of a command. "One between quotes can have spaces". */
export const wordsOf = line =>
  [...line.matchAll(/"([^"]*)"?|'([^']*)'?|[^\s"']+/g)].map(
    ([word, double, single]) => double ?? single ?? word
  );

/** tools\dice.myth and ./tools/dice.myth are both tools/dice.myth */
export const plainPath = path =>
  path
    .replace(/\\/g, "/")
    .replace(/^(\.?\/)+/, "")
    .replace(/\/+$/, "");

/** What comes after myth: {path, options}, or a problem. */
export function readMyth(words) {
  const options = {};
  const paths = [];
  for (const word of words) {
    if (!word.startsWith("-")) paths.push(plainPath(word));
    else if (OPTIONS.includes(word.slice(2)) && word.startsWith("--")) {
      options[word.slice(2)] = true;
    } else {
      return { problem: `Unknown option '${word}'. Try: myth --help` };
    }
  }
  if (paths.length > 1) {
    const problem = "Say one file, the one with the OLYMPUS";
    return { problem: `${problem}. It can SUMMON the others` };
  }
  return { path: paths[0], options };
}

/** What is in a folder, or null when there is no such folder. */
export function inFolder(folder, paths) {
  const start = folder && folder !== "." ? `${folder}/` : "";
  const inside = paths
    .filter(path => path.startsWith(start))
    .map(path => path.slice(start.length).replace(/\/.*/s, "/"));
  if (start && !inside.length) return null;
  const isFile = name => !name.endsWith("/");
  return [...new Set(inside)].sort(
    (a, b) => isFile(a) - isFile(b) || a.localeCompare(b)
  );
}

/**
 * What Tab does with a line that isn't done.
 * @returns {{line: string, options: string[]}} the line with as much as is sure,
 *   and what it could become when there is more than one way
 */
export function complete(line, paths) {
  const [, before, open, word] = /^(.*?)(["']?)([^\s"']*)$/s.exec(line) || [];
  if (word === undefined) return { line, options: [] };
  const [command] = wordsOf(before);
  let all;
  if (!command) all = COMMANDS.map(name => `${name} `);
  else if (word.startsWith("-")) {
    all = command === "myth" ? OPTIONS.map(name => `--${name} `) : [];
  } else {
    // One folder at a time, like every terminal
    const folder = /^(.*\/)?/.exec(word)[0];
    const inside = inFolder(folder.slice(0, -1), paths) || [];
    all = inside.map(name => folder + name + (name.endsWith("/") ? "" : " "));
  }
  const options = all.filter(option => option.startsWith(word));
  if (!options.length) return { line, options };
  let sure = options[0];
  while (!options.every(option => option.startsWith(sure))) {
    sure = sure.slice(0, -1);
  }
  const name = sure.trimEnd();
  const quoted = open || (/\s/.test(name) ? '"' : "");
  const done = quoted && sure !== name ? `${name}${quoted} ` : sure;
  return {
    line: before + quoted + done,
    options: options.length > 1 ? options.map(option => option.trim()) : []
  };
}
