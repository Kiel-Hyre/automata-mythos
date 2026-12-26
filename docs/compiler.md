# How the compiler works

```
 source text
     |  lexer.rs      cut into tokens
     |  compiler.rs   find the files it summons, and cut those up too
     |  parser.rs     build a syntax tree
     |  checker.rs    give names and values a meaning and a type
     |  linter.rs     warn about what is probably a mistake
     |  optimizer.rs  work out what is already known
     |  codegen.rs    write WebAssembly instructions
     |  wasm.rs       encode them
     v
 .wasm module ---> Node.js runs it (myth/runner/)
```

The compiler is written in [Rust](https://www.rust-lang.org/), without any
library, and is in `myth/src/`. It is compiled to WebAssembly itself, into the
file `myth/compiler.wasm`. That way it runs everywhere, and can't touch anything:
text goes in, and a program or a list of errors comes out. `compiler.rs` runs
every step, and stops at the first one that finds errors. The terminal shows the
steps:

```
Lexer           20 tokens
Summoner        brought in basics.myth
Parser          syntax tree with 146 nodes
Checker         names and types fit
Optimizer       1 value worked out, 6 unused QUESTs left out
Code generator  819 bytes of WebAssembly
```

It is a compiler and not an interpreter: it never runs your program, it only
turns it into a WebAssembly module. Node.js, or a browser, then turns that into
the machine code of your computer and runs it.

## 1. Lexer: `lexer.rs`

Turns text into tokens, such as `GOLD`, `ID` and `PLUS_OP`. It looks at one
character to know what starts there: a name, a number, a text, a comment or a
sign. Then it reads on until that ends.

When there is a `SUMMON` at the top, the **Summoner** in `compiler.rs` looks for
that file among the other files of the project and in `library/`. It cuts them
into tokens too, and stops when files need each other in a circle.

## 2. Parser: `parser.rs`

Checks that the tokens form a program, and builds the tree from `nodes.rs`. Every
part of the language has a method that reads it: the one for `TRIAL` reads a `(`,
asks for an expression, reads a `)`, and asks for a block. A block can have a
`TRIAL` in it again, so these methods call each other. This is called *recursive
descent*.

`1 + 2 * 3` becomes a tree with the `*` below the `+`. Every operator has a
strength, and the stronger ones take their values first.

On an unexpected token, the parser knows which tokens would have been fine. If a
`;` or a closing bracket is the missing piece, it reports that, adds it and goes
on, so you see more than one mistake at a time.

## 3. Checker: `checker.rs`

`GOLD x = "text";` has perfect grammar, but makes no sense. The checker walks
the tree and

- connects every name to its declaration, and tells where a name from another
  file should come from
- works out the type of every expression
- adds the conversions that happen by themselves, such as `GOLD` to `SILVER`
- checks that `STOP`, `BESTOW` and the like are somewhere they can work, and
  that a quest with a `REWARD` always gives one
- follows every `PANDORA`, so that it can't be changed under another name

A quest like `QUEST last<T>(T list[])` is checked once without knowing `T`, which
finds the mistakes that are wrong for every type. Each call then says what `T`
is. The checker copies the quest for that type, unless there already is such a
copy, and checks the copy like any other quest. In the **WebAssembly** tab they
are called `$quest_last<GOLD>` and `$quest_last<SONG>`.

After that the **linter** in `linter.rs` looks for programs that are right but
strange, like a variable that nothing uses. Those are warnings, and don't stop
the program.

## 4. Optimizer: `optimizer.rs`

Makes the tree smaller, without changing what the program does:

- it works out what it can already know: `60 * 60` becomes `3600`
- it fills in each `PANDORA` with its value
- it leaves out what can never run, and quests that nothing calls

Something that would go wrong, like `1 / 0`, is left as it is. The program then
still stops at that line with an explanation.

## 5. Code generator: `codegen.rs`

Walks the tree once more and writes instructions. WebAssembly is a stack
machine: each instruction takes its inputs from a stack and puts its answer
back. With a `GOLD n`, `ECHO(n * 8);` becomes

```
local.get $n_0
i64.const 8
i32.const 2          the line and column, for when it goes wrong
i32.const 10
call $gold_mul       multiplies, and checks that it still fits
call $gold_to_song
call $echo
```

Press **Run** and open the **WebAssembly** tab to see it for your own programs.
From the command line:

```
myth examples/fizzbuzz.myth --wat
```

| Mythos | WebAssembly |
| --- | --- |
| `GOLD` | `i64` |
| `SILVER` | `f64` |
| `FATE` | `i32`, 0 or 1 |
| `SONG`, array, `CHEST` | `i32`, an address in memory |
| a variable that holds a `QUEST` | `i32`, a place in the table of quests |

`add(2, 3)` becomes a `call` when `add` is a quest. When it is a variable that
holds one, the program has to look up which quest that is. Every quest that is
used like that gets a place in a table, and `call_indirect` runs the one at that
place.

`wasm.rs` writes the result in two ways: the binary format that computers load,
and the text format for people. It leaves out every function the program doesn't
use.

## 6. Runtime

WebAssembly has numbers and memory, but no text, arrays or printing. Two parts
fill that in:

- `runtime.txt` has functions written in WebAssembly that are added to the
  program: handing out memory, joining `SONG`s, showing numbers, checking
  indexes.
- `myth/runner/mythos.mjs` gives the program what it can't do by itself: `echo`,
  `offer`, `pow`, `fail`, and what the libraries ask of the computer.

### The libraries

The files in `myth/library/` are Mythos, and are compiled together with your
program. Sorting a list, reading JSON, working out a sine and making luck are all
quests that you can read. A `QUEST` without a block, like
`QUEST read(SONG path) REWARD SONG;` in `std.files`, is one of two things:

- a few instructions of WebAssembly from `runtime.txt`, such as for
  `std.string.code`, because Mythos can't look into memory
- something that only the computer can do, such as reading a file. That is a
  function in `myth/runner/computer.mjs`, or in `myth/page.mjs` for the page

Only the files of Mythos itself can have such a quest.

### Locks

A program can only do what is in its imports, so it can't reach anything by
itself. For what it asks of the computer there are two locks.

1. `computer.mjs` looks at every path before it is used, also at where links
   point to, and refuses what is outside the folder.
2. The program runs in a Node.js process that is started with `--permission`.
   Node.js itself then refuses all other files and programs.

On the page the process can't write at all and only read Mythos itself. Its files
are in memory, and it has nothing of the settings of the server. Django ends it
when it takes too long.

### Giving memory back

`$alloc` hands out memory for each `SONG`, array and `CHEST`. When it has handed
out enough, `$collect` finds the blocks that the program can still reach, and
makes the others free to use again.

1. **Mark.** Start at the variables outside every quest and at the variables of
   the quests that are busy, and follow each address in those blocks. Everything
   that is reached gets a mark.
2. **Sweep.** Go through the memory from start to end. Blocks without a mark
   become free, and free blocks next to each other are joined.

The collector can't look into the variables of WebAssembly. So each quest also
writes the addresses it uses in a *frame*, a list in memory. The code generator
adds that, but only to quests that need it. A program that never makes anything
new, like one with only numbers, has no collector at all.

It only runs at the start of a quest and of each round of a loop. In the middle
of a calculation there could be an address that isn't in any variable yet, so
where a calculation calls a quest, `keep` in `codegen.rs` puts that address in
the frame first.

A mistake here would only show when the collector runs at a bad moment.
`stress.test.mjs` therefore runs the test programs again with the collector
running at every chance, and writes over all memory that is given back.

### Copying with GEMINI

`GEMINI(x)` calls `$twin`, which copies a block and then everything the copy
leads to. It writes in front of each original where its copy is. That way
something it meets twice is copied once, and a circle comes to an end. It keeps
its own list of what is left to do instead of calling itself, so a very long
chain of `CHEST`s is no problem.

The top of `runtime.rs` explains how values are laid out in memory.

## The formatter: `formatter.rs`

It works on tokens and not on the tree, because the tree has no comments. It
only changes the space between tokens, so it can't change what a program does.

## Limits

- A program can use up to 256 MB at the same time, and 64 MB on the page.
- Expressions and blocks can be 400 deep in each other, arrays 32 and `CHEST`s
  100. A quest can have 100 parameters.
- On the page, a program can be busy for 10 seconds and show 10,000 lines. A file
  can be up to 100,000 characters. A project can have 50 files, and 300,000
  characters in all of them together.

## Adding something to the language

As an example, this is what a `DOUBLE(x)` expression would take:

1. `lexer.rs`: add `Double "DOUBLE" "reserved word"` to the list of tokens.
2. `nodes.rs`: add a kind of node, `Double { value: Id }`.
3. `parser.rs`: read `DOUBLE`, `(`, an expression and `)`, and add the node.
4. `checker.rs`: check the value and give back the type.
5. `codegen.rs`: write the instructions.
6. `web/src/editor/words.mjs`: add it to `WORDS`, for the colors and suggestions.
7. Run `node build.mjs` in the folder `myth`.
8. Add tests, use it in `examples/odyssey.myth`, and describe it in
   [language.md](language.md). Tests fail when you forget the example or the
   suggestions.

Rust helps here: it points out most places that don't know the new node yet.

If it can be written in Mythos, it is easier to add a quest to a file in
`myth/library/`.
