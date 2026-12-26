// What the editor suggests while someone types. Run it with: node --test src/editor
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { describe, test } from "node:test";
import { check } from "../../../myth/compiler.mjs";
import {
  lineForSummon,
  mainFile,
  NATIVE,
  parameterHelp,
  PARENTHESES,
  renameSummoned,
  suggest,
  WORDS
} from "./words.mjs";

const equal = assert.deepStrictEqual;
const myth = new URL("../../../myth/", import.meta.url);
const read = path => readFileSync(new URL(path, myth), "utf8");
const LIBRARY = Object.fromEntries(
  readdirSync(new URL("library/", myth), { recursive: true })
    .filter(path => path.endsWith(".myth"))
    .map(path => [
      path.replace(/\.myth$/, "").replace(/[\\/]/g, "."),
      read(`library/${path.replace(/\\/g, "/")}`)
    ])
);

test("a file that gets another name", () => {
  const rename = (from, to, before) => renameSummoned(before, from, to);
  const program = `SUMMON "tools.dice"; ?? "tools.dice" tools.dice.x
SUMMON "tools.dicey";
OLYMPUS |<| ECHO("tools.dice.x" + tools.dice.roll(1) + mytools.dice.a + tools.dicey.b); |>|`;
  equal(
    rename("tools.dice", "games.luck", program),
    `SUMMON "games.luck"; ?? "tools.dice" tools.dice.x
SUMMON "tools.dicey";
OLYMPUS |<| ECHO("tools.dice.x" + games.luck.roll(1) + mytools.dice.a + tools.dicey.b); |>|`
  );
  const short = 'SUMMON "tools/dice.myth" AS d; OLYMPUS |<| d.roll(1); |>|';
  equal(
    rename("tools.dice", "dice", short),
    'SUMMON "dice" AS d; OLYMPUS |<| d.roll(1); |>|'
  );
  equal(
    rename("tools.dice", "dice", 'SUMMON "tools.dice"; GOLD a = tools.dice.x;'),
    'SUMMON "dice"; GOLD a = x;'
  );
  equal(
    rename("dice", "tools.dice", 'SUMMON "dice"; GOLD a = x;'),
    'SUMMON "tools.dice"; GOLD a = x;'
  );
  const other = "OLYMPUS |<| tools.dice.roll(1); |>|";
  equal(rename("tools.dice", "dice", other), other);
});

const PROGRAM = `?? Cerberus isn't a name
CHEST Hero |<| SONG name; GOLD cunning = LEAST(1, cost), age; |>|
GOLD cost = 1, coins[2] = {1, copy};
PANDORA SONG CITY = "Corinth";
?? Gets a hero
?? up a cliff.
QUEST climb(Hero champion, GOLD cliff[]) |<| |>|
QUEST rest() |<| |>|
OLYMPUS |<|
  CHRONO (GOLD count PAST 1 FUTURE 3) |<| |>|
  `;
const GODS = `SUMMON "titans";
?? QUEST fake(GOLD a)
CHEST God |<| SONG domain; |>|
GOLD zeal;
?? Zaps someone.
QUEST zap(God who,
  GOLD volts) |<| GOLD zeta; |>|
OLYMPUS |<| GOLD zest; |>|
`;
const FILES = { ...LIBRARY, gods: GODS, titans: "GOLD zoom;" };

/** Each typed text with the names that have to come up behind `program`. */
function suggests(cases, program = PROGRAM) {
  for (const [typed, expected] of Object.entries(cases)) {
    const { options } = suggest(program + typed, "\n|>|\n", FILES);
    // The others are in "what is not summoned yet"
    const found = options.filter(option => !("summon" in option));
    equal(
      found.map(option => option.text),
      expected,
      typed
    );
  }
}

/** The names that come up, without words, and what they need to be summoned. */
const names = (before, files) =>
  suggest(before, "; |>|", files)
    .options.filter(option => !(option.text in WORDS))
    .map(option =>
      option.summon ? [option.text, option.summon] : [option.text]
    );

const help = (before, files = FILES) => parameterHelp(before, "", files);

test("the words are those of the compiler", () => {
  const lexer = read("src/lexer.rs");
  const reserved = [
    ...lexer.matchAll(/"(\w+)" "reserved word"/g)
  ].map(([, name]) => name.replace("_OP", ""));
  equal(
    Object.keys(WORDS).sort(),
    [...reserved.filter(word => word !== "BOOL"), "BLESSED", "CURSED"].sort()
  );
  const natives = /const NATIVE[^=]*= \[([^\]]*)\]/.exec(
    read("src/library.rs")
  )[1];
  equal(
    Object.keys(NATIVE).sort(),
    [...natives.matchAll(/"([A-Z]+)"/g)].map(([, name]) => name).sort()
  );
});

describe("Suggestions", () => {
  test("names and words", () => {
    suggests({
      A: ["AND", "AS"],
      a: ["AND", "AS"],
      C: [
        ...["CHEST", "CHOP", "CHRONO", "CITY", "CURSED"],
        ...["champion", "cliff", "climb", "coins", "cost", "count"]
      ],
      co: ["coins", "cost", "count"],
      IN: [], // there is nothing left to add
      "ECHO(h": ["HEAD", "HERMES", "HYDRA", "Hero"],
      'ECHO("a?? \\"" + r': ["rest", "RETRIAL", "REWARD"],
      // Fields, but only behind a dot
      "h.": ["age", "cunning", "name"],
      "h.c": ["cunning"],
      "heroes[1].n": ["name"],
      ag: [],
      // Nothing to suggest
      "": [],
      "1": [],
      "1.": [],
      "1.5 + 2.": [],
      "?? a": [],
      'ECHO("a': [],
      'ECHO("a") ?? "s" a': [],
      // A new name
      "GOLD s": [],
      "Hero h": [],
      "QUEST l": [],
      "HERMES (SONG c": [],
      "HERMES (SONG c I": ["IN"]
    });
  });

  test("other files", () => {
    suggests(
      {
        z: ["zap", "zeal"], // not what is inside its blocks, or in titans
        G: ["GEMINI", "GOLD", "God", "gift"],
        "God g": [],
        "x.d": ["domain"],
        M: []
      },
      'SUMMON "gods"; GOLD gift;\nOLYMPUS |<|\n  '
    );
    suggests(
      { M: ["MEASURE"], SO: ["SONG", "SORT"], T: ["TOTAL", "TRIAL"] },
      'SUMMON "basics";\nOLYMPUS |<|\n  '
    );
    const [first, ...others] = Object.keys(LIBRARY).sort();
    suggests(
      {
        '"': [first, "gods", ...others, "titans"],
        '"std.f': ["std.files"],
        '"g': ["gods"],
        '"gods': [],
        '"x': []
      },
      "SUMMON "
    );
    suggests({ z: [] }, '?? SUMMON "gods";\n');
  });

  test("what is not summoned yet", () => {
    const files = {
      ...LIBRARY,
      party: `SUMMON "basics"; CHEST Hero |<| SONG hero_name; |>|
        PANDORA GOLD HOPE = 1; QUEST hit(GOLD hurt) |<| GOLD hidden; |>|`,
      program: "QUEST hidden() |<| |>| OLYMPUS |<| |>|",
      needs_us: 'SUMMON "main"; QUEST hidden() |<| |>|',
      circle: 'SUMMON "needs_us"; QUEST hidden() |<| |>|'
    };
    for (const [before, expected] of [
      [
        "OLYMPUS |<| h",
        [
          ["std.json.has", "std.json"],
          ["HOPE", "party"],
          ["Hero", "party"],
          ["hit", "party"]
        ]
      ],
      ["OLYMPUS |<| hit", [["hit", "party"]]],
      ["OLYMPUS |<| MEAS", [["MEASURE", "basics"]]],
      [
        'SUMMON "party"; OLYMPUS |<| h',
        [["hit"], ["HOPE"], ["Hero"], ["std.json.has", "std.json"]]
      ],
      ["QUEST hit() |<| |>| OLYMPUS |<| hi", [["hit"]]],
      ["OLYMPUS |<| x.h", []]
    ]) {
      equal(names(before, files), expected, before);
    }
  });

  test("a short name for a file", () => {
    const program =
      'SUMMON "gods" AS g; SUMMON "basics" AS b;\nOLYMPUS |<|\n  g.God zeus; ';
    suggests(
      {
        "g.": ["God", "zap", "zeal"],
        "g.z": ["zap", "zeal"],
        "g.God a": [],
        g: ["g", "GEMINI", "GOLD"],
        z: ["zeus"],
        "zeus.": ["domain"],
        "zeus.g": [],
        "b.M": ["MEASURE"],
        "b.SO": ["SORT"]
      },
      program
    );
    suggests({ "": [], a: [] }, 'SUMMON "gods" AS ');
    const zap = help(`${program}g.zap(zeus, `);
    equal([zap.parameters, zap.active], [["God who", "GOLD volts"], 1]);
    equal(help(`${program}b.MEASURE(`).parameters, ["SONG or array"]);
    equal(help(`${program}zap(`), null);
  });

  test("folders", () => {
    const files = {
      "std.files":
        "?? a\nQUEST read(SONG path) REWARD SONG;\n?? b\nQUEST remove(SONG path);\nQUEST rest();",
      "a.b.sea": GODS
    };
    const summoned =
      'SUMMON "std.files"; SUMMON "a/b/sea.myth"; OLYMPUS |<| a.b.sea.God zeus; ';
    for (const [before, expected] of Object.entries({
      "OLYMPUS |<| st": [["std"]],
      "OLYMPUS |<| std.": [["files"]],
      "OLYMPUS |<| a.": [["b"]],
      "OLYMPUS |<| std.files.r": [
        ["read", "std.files"],
        ["remove", "std.files"]
      ],
      "OLYMPUS |<| rea": [["std.files.read", "std.files"]],
      [`${summoned}std.files.r`]: [["read"], ["remove"]],
      [`${summoned}rea`]: [],
      [`${summoned}std . files.rem`]: [["remove"]],
      [`${summoned}a.b.sea.G`]: [["God"]],
      [`${summoned}ze`]: [["zeus"]],
      [`${summoned}zeus.d`]: [["domain"]],
      [`${summoned}std.f`]: [["files"]]
    })) {
      equal(names(before, files), expected, before);
    }
    const { name, parameters } = help(`${summoned}std.files.read(`, files);
    equal([name, parameters], ["read", ["SONG path"]]);
  });

  test("block comments", () => {
    const program = `?* QUEST fake() SUMMON "gods";
 GOLD hidden; *?
?* Climbs
   up. *?
QUEST climb(GOLD height) |<| |>|
`;
    suggests(
      {
        hi: [],
        f: ["FATE", "FUTURE"],
        z: [],
        cl: ["climb"],
        "?* c": [],
        "?* a *? cl": ["climb"],
        "?*\n c": []
      },
      `${program}OLYMPUS |<| `
    );
    equal(help(`${program}climb(`).detail, "Climbs up.");
    equal(help(`${program}?* climb(`), null);
  });

  test("quests in variables", () => {
    const program = `${PROGRAM.replace(
      "OLYMPUS",
      `CHEST Kit |<| QUEST tool = climb; |>|
      QUEST go(QUEST<GOLD> how(GOLD volume, SONG tone), GOLD far) REWARD QUEST<GOLD>(GOLD vast) |<| |>|
      OLYMPUS`
    )}QUEST yonder = rest; QUEST<QUEST<GOLD>(GOLD vain)> yes = go; Kit kit; `;
    suggests(
      {
        y: ["yes", "yonder"],
        v: ["VERDICT"],
        "kit.": ["age", "cunning", "name", "tool"],
        ho: ["how"],
        "QUEST<GOLD> n": [],
        "QUEST<GO": ["GOLD", "go"]
      },
      program
    );
    for (const [typed, expected] of Object.entries({
      "yonder(": [],
      "kit.tool(": ["Hero champion", "GOLD cliff[]"],
      "how(": ["GOLD volume", "SONG tone"],
      "yes(": ["QUEST<GOLD> how(GOLD volume, SONG tone)", "GOLD far"],
      "tool(": undefined,
      "QUEST<GOLD> how(": undefined
    })) {
      equal(help(program + typed)?.parameters, expected, typed);
    }
  });

  test("generics", () => {
    const program =
      "?? Shows it\nQUEST show<Thing, U>(Thing item, U unit) |<| Thing thirst; ";
    suggests(
      {
        Th: ["Thing", "thirst"],
        i: ["item", "IN"],
        "Thing n": [],
        U: ["U", "unit"]
      },
      program
    );
    const { parameters, detail } = help(`${program}show(1, `);
    equal([parameters, detail], [["Thing item", "U unit"], "Shows it"]);
    equal(help(`${program}QUEST a<T>(`), null);
    const lib = "QUEST f<Thing>(Thing a) |<| |>|";
    const { options } = suggest('SUMMON "lib"; OLYMPUS |<| T', "", { lib });
    equal(
      options.map(option => option.text),
      ["TRIAL"]
    );
  });

  test("the word itself is not one", () => {
    equal(suggest("OLYMPUS |<| co", "unt; |>|").options.length, 0);
    equal(suggest("GOLD count; co", "unt; |>|").options.length, 1);
  });

  test("names that JavaScript also has", () => {
    const program = `SUMMON "constructor"; CHEST A |<| GOLD constructor, toString; |>|
CHEST B |<| GOLD constructor; |>| QUEST valueOf() |<| |>| OLYMPUS |<| `;
    suggests({ "a.to": ["toString"], val: ["valueOf"] }, program);
    equal(suggest(`${program}a.con`, "", {}).options, [
      { text: "constructor", detail: "in A, B" }
    ]);
    equal(help(`${program}valueOf(`, {}).parameters, []);
    equal(help(`${program}constructor(`, {}), null);
  });
});

test("where a SUMMON goes", () => {
  for (const [source, line] of [
    ["", 0],
    ["OLYMPUS |<|\n|>|", 0],
    ["?? hi\nGOLD x;", 0],
    ['SUMMON "a";\nGOLD x;', 1],
    ['?? hi\nSUMMON "a";\n\n  SUMMON "b";\nOLYMPUS |<|\nSUMMON "c";', 4]
  ]) {
    equal(lineForSummon(source), line, source);
  }
});

test("the file that Run starts with", () => {
  const files = {
    other: 'SUMMON "nowhere"; OLYMPUS |<| |>|',
    gods: GODS,
    titans: "?? OLYMPUS",
    lonely: 'SUMMON "lonely";',
    middle: 'SUMMON "low";',
    low: 'SUMMON "middle";',
    play: 'SUMMON "middle.myth"; OLYMPUS |<| |>|'
  };
  const expected = {
    other: "other",
    gods: "gods",
    titans: "gods",
    lonely: "lonely",
    middle: "play",
    low: "play",
    play: "play"
  };
  for (const [name, main] of Object.entries(expected)) {
    equal(mainFile(name, files), main, name);
  }
});

test("parameters", () => {
  const climb = ["Hero champion", "GOLD cliff[]"];
  const up = "Gets a hero up a cliff.";
  const program = `SUMMON "gods"; SUMMON "basics";\n${PROGRAM}`;
  for (const [typed, expected] of Object.entries({
    "climb(": ["climb", climb, 0, up],
    "climb(h, ": ["climb", climb, 1, up],
    "climb(f(1, 2), a[1": null,
    'climb(f(1, 2), "a, (b", ': ["climb", climb, 2, up],
    'climb("a, (': ["climb", climb, 0, up],
    "rest(": ["rest", [], 0, ""],
    "zap(z, ": ["zap", ["God who", "GOLD volts"], 1, "Zaps someone."],
    "SORT(": [
      "SORT",
      ["GOLD numbers[]"],
      0,
      "Puts an array in order, from small to big."
    ],
    "LEAST(1,": [
      "LEAST",
      ["number a", "number b"],
      1,
      "The smallest of two numbers."
    ],
    "ECHO(LEAST(1, 2)": [
      "ECHO",
      ["what to show"],
      0,
      "Leave it empty to show an empty line."
    ],
    "climb(h, c); (": null,
    "nothing(": null,
    "fake(": null,
    "QUEST climb(": null,
    "ECHO(1)": null,
    "(1 + ": null
  })) {
    const found = parameterHelp(program + typed, "\n|>|\n", FILES);
    if (found) {
      const { start, name, parameters, active, detail } = found;
      assert.ok((program + typed).slice(start).startsWith(`${name}(`));
      equal([name, parameters, active, detail], expected, typed);
    } else {
      equal(found, expected, typed);
    }
  }
});

test("words that need parentheses", () => {
  const places = [
    "",
    "GOLD x = ",
    "TRIAL (BLESSED) |<| |>| ",
    "HYDRA (1) |<| "
  ];
  const needsThem = word =>
    places.some(place => {
      // The compiler complains about the ( itself when there can't be one
      const before = `OLYMPUS |<| ${place}${word} `;
      const [error] = check(`${before}(`).errors;
      return error.char_line > before.length + 1;
    });
  // These two can have them, around what comes next
  const others = ["BESTOW", "NOT"];
  equal(
    Object.keys(WORDS)
      .filter(needsThem)
      .sort(),
    [...others, ...Object.keys(PARENTHESES)].sort()
  );
});
