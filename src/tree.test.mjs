import { deepStrictEqual as equal } from "node:assert";
import { test } from "node:test";

import { foldersOf, treeRows } from "./tree.mjs";

const show = (paths, closed = []) =>
  treeRows(
    paths.map(path => ({ path })),
    folder => closed.includes(folder)
  ).map(({ kind, name, depth, isOpen }) => {
    const mark = kind === "file" ? "" : isOpen ? "v " : "> ";
    return "  ".repeat(depth) + mark + name;
  });

test("folders come first, with what is in them", () => {
  const paths = ["b.myth", "tools/z.myth", "a.myth", "tools/x/y.myth"];
  equal(show(paths), [
    "v tools",
    "  v x",
    "    y.myth",
    "  z.myth",
    "a.myth",
    "b.myth"
  ]);
  equal(show(paths, ["tools"]), ["> tools", "a.myth", "b.myth"]);
  equal(show(paths, ["tools/x"]).slice(0, 3), ["v tools", "  > x", "  z.myth"]);
  equal(show([]), []);
});

test("a folder knows every file in it", () => {
  const items = ["a/b/c.myth", "a/d.myth", "e.myth"].map(path => ({ path }));
  const [a, b] = treeRows(items, () => false);
  equal(a.items, items.slice(0, 2));
  equal([b.path, b.folder, b.items], ["a/b", "a", items.slice(0, 1)]);
});

test("a folder and a file with one name", () => {
  equal(show(["dice.myth", "dice.myth/x.txt", "constructor/a"]), [
    "v constructor",
    "  a",
    "v dice.myth",
    "  x.txt",
    "dice.myth"
  ]);
});

test("the folders around a file", () => {
  equal(foldersOf("a/b/c.myth"), ["a", "a/b"]);
  equal(foldersOf("c.myth"), []);
});
