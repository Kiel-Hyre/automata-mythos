import { deepStrictEqual as equal } from "node:assert";
import { test } from "node:test";

import {
  complete,
  inFolder,
  plainPath,
  readMyth,
  wordsOf
} from "./commands.mjs";

const PATHS = [
  "hello.myth",
  "heroes.myth",
  "my game.myth",
  "notes.txt",
  "tools/dice.myth",
  "tools/deep/x.myth"
];

test("words", () => {
  equal(wordsOf('  myth  "my game.myth" --run '), [
    "myth",
    "my game.myth",
    "--run"
  ]);
  equal(wordsOf("cat 'a b' \"open"), ["cat", "a b", "open"]);
  equal(wordsOf("   "), []);
});

test("paths", () => {
  for (const path of [
    "tools\\dice.myth",
    "./tools/dice.myth",
    "/tools/dice.myth"
  ]) {
    equal(plainPath(path), "tools/dice.myth");
  }
  equal(plainPath("tools/"), "tools");
  equal(plainPath("."), ".");
});

test("myth", () => {
  equal(readMyth(["--run", "./a.myth", "--wat"]), {
    path: "a.myth",
    options: { run: true, wat: true }
  });
  equal(readMyth([]), { path: undefined, options: {} });
  equal(readMyth(["a", "b"]).problem.slice(0, 12), "Say one file");
  for (const option of ["--fast", "-run", "--", "--constructor"]) {
    equal(
      readMyth(["a.myth", option]).problem,
      `Unknown option '${option}'. Try: myth --help`
    );
  }
});

test("folders", () => {
  equal(inFolder("", PATHS), [
    "tools/",
    "hello.myth",
    "heroes.myth",
    "my game.myth",
    "notes.txt"
  ]);
  equal(inFolder("tools", PATHS), ["deep/", "dice.myth"]);
  equal(inFolder(".", PATHS), inFolder("", PATHS));
  equal(inFolder("too", PATHS), null);
  equal(inFolder("", []), []);
});

test("Tab", () => {
  const cases = {
    "": ["", ["myth", "ls", "cat", "clear", "help"]],
    m: ["myth ", []],
    c: ["c", ["cat", "clear"]],
    "myth hel": ["myth hello.myth ", []],
    "myth he": ["myth he", ["hello.myth", "heroes.myth"]],
    "myth h": ["myth he", ["hello.myth", "heroes.myth"]],
    "cat too": ["cat tools/", []],
    "cat tools/": ["cat tools/d", ["tools/deep/", "tools/dice.myth"]],
    "cat tools/di": ["cat tools/dice.myth ", []],
    "myth my": ['myth "my game.myth" ', []],
    "myth hello.myth --r": ["myth hello.myth --run ", []],
    "myth hello.myth --": [
      "myth hello.myth --",
      [
        "--run",
        "--compile",
        "--format",
        "--wat",
        "--trust",
        "--version",
        "--help"
      ]
    ],
    "ls --r": ["ls --r", []],
    "myth zzz": ["myth zzz", []],
    'cat "my': ['cat "my game.myth" ', []]
  };
  for (const [line, [done, options]] of Object.entries(cases)) {
    equal(complete(line, PATHS), { line: done, options }, line);
  }
});
