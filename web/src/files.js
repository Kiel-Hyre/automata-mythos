// The files of the project, kept in this browser: {id, name, code, isLibrary,
// copy}. copy is the last text that is also on the computer of the visitor.
import { recall, remember } from "@/storage";

export const KEY = "files";
// Apart from the files, so that this page can be open twice. See takeOver
const TABS = "tabs";

const unixLines = text => text.replace(/\r\n?/g, "\n");

const read = context =>
  new Map(
    context
      .keys()
      // "./tools/dice.myth" is "tools.dice" for SUMMON
      .map(path => [
        path.slice(2, -".myth".length).replace(/\//g, "."),
        unixLines(context(path))
      ])
  );

/** Maps from the name of a file to its text. */
export const EXAMPLES = read(require.context("../../examples", true, /\.myth$/));
export const LIBRARY = read(
  require.context("../../myth/library", true, /\.myth$/)
);

let lastId = 0;

export function toFile(name, code = "", copy = null) {
  const isLibrary = LIBRARY.has(name);
  return {
    id: ++lastId,
    name,
    code: isLibrary ? LIBRARY.get(name) : unixLines(code),
    copy: copy === null ? null : unixLines(copy),
    isLibrary
  };
}

/** The files of the last visit, and which ones have a tab. */
export function loadFiles() {
  const saved = recall(KEY, []);
  const files = (saved.length ? saved : beforeTabs())
    .map(({ name, code }) => toFile(name, code))
    .filter(({ isLibrary }) => !isLibrary)
    .concat([...LIBRARY.keys()].map(name => toFile(name)));

  const { open, active } = recall(TABS, { open: [], active: "" });
  const isOpen = ({ name }) => open.includes(name);
  const front =
    files.find(({ name }) => name === active) || files.find(isOpen) || files[0];
  return {
    files,
    openIds: files
      .filter(file => file === front || isOpen(file))
      .sort((a, b) => open.indexOf(a.name) - open.indexOf(b.name))
      .map(({ id }) => id),
    activeId: front.id
  };
}

/** This page used to remember one program, under two other keys. */
function beforeTabs() {
  let name = "hello";
  let code = EXAMPLES.get(name);
  try {
    const old = localStorage.getItem("code");
    if (old !== null) {
      code = old;
      name = localStorage.getItem("name") || "Untitled";
    }
  } catch {
    // Nothing is remembered in this browser
  }
  return [{ name, code }];
}

/** @returns {boolean} whether they are kept */
export function storeFiles(files, openIds, activeId) {
  const nameOf = id => files.find(file => file.id === id).name;
  const own = files.filter(({ isLibrary }) => !isLibrary);
  return (
    remember(
      KEY,
      own.map(({ name, code }) => ({ name, code }))
    ) && remember(TABS, { open: openIds.map(nameOf), active: nameOf(activeId) })
  );
}

/** name, or name-2 and so on when that one is taken. */
export function freeName(name, files) {
  const isTaken = option => files.some(file => file.name === option);
  let option = name;
  for (let number = 2; isTaken(option); number++) option = `${name}-${number}`;
  return option;
}

/** Would nothing be lost if this file is gone? */
export const hasCopy = ({ name, code, copy }) =>
  !code.trim() ||
  code === copy ||
  code === EXAMPLES.get(name.replace(/-\d+$/, ""));
