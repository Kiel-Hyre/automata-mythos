# How the compiler works

```
 source text
     |  lex.py       cut into tokens
     |  compiler.py  find the files it summons, and cut those up too
     |  syn.py       build a syntax tree
     |  check.py     give names and values a meaning and a type
     |  lint.py      warn about what is probably a mistake
     |  optimize.py  work out what is already known
     |  codegen.py   write WebAssembly instructions
     |  wasm.py      encode them
     v
 .wasm module ---> the browser runs it (src/runtime/)
```

The compiler is in `backend/apps/lexxer/generate/myth/`. `compile_source` in
`compiler.py` runs every step, and stops at the first one that finds errors.
The terminal shows the steps of every run:

```
Lexer           20 tokens
Summoner        brought in basics.myth
Parser          syntax tree with 146 nodes
Checker         names and types fit
Optimizer       1 value worked out, 6 unused QUESTs left out
Code generator  819 bytes of WebAssembly
```

It is a compiler and not an interpreter: it never runs your program, it only
turns it into a WebAssembly module. **The server only compiles.** Programs run
in the visitor's own browser, so nothing a visitor writes is ever executed on
the server.

## 1. Lexer: `lex.py`

Turns text into tokens, such as `GOLD`, `ID` and `PLUS_OP`. Each `t_` method has
a regular expression in its docstring. [PLY](https://www.dabeaz.com/ply/)
combines them into one automaton. PLY itself is in `generate/ply/`.

When there is a `SUMMON` at the top, the **Summoner** in `compiler.py` looks for
that file among the other files of the project and in `library/`. It cuts them
into tokens too, and stops when files need each other in a circle. After
`SUMMON "arena" AS a;` the parser gets `a.hit` as one name, so it fits wherever
a name does.

## 2. Parser: `syn.py`

Checks that the tokens form a program, and builds the tree from `nodes.py`.
Each `p_` method has a grammar rule in its docstring, and PLY turns those into
an LALR(1) parsing table.

`1 + 2 * 3` becomes a tree with the `*` below the `+`. That comes from the
`precedence` table at the top of the class.

The grammar has no conflicts, and a test keeps it that way. If you add a rule
and `test_the_grammar_has_no_conflicts` fails, two rules can match the same
text.

On an unexpected token, `p_error` works out which tokens would have been fine.
If a `;` or a closing bracket is the missing piece, it reports that, adds it
and goes on, so you see more than one mistake at a time.

## 3. Checker: `check.py`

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

After that the **linter** in `lint.py` looks for programs that are right but
strange, like a variable that nothing uses. Those are warnings, and don't stop
the program.

## 4. Optimizer: `optimize.py`

Makes the tree smaller, without changing what the program does:

- it works out what it can already know: `60 * 60` becomes `3600`
- it fills in each `PANDORA` with its value
- it leaves out what can never run, and quests that nothing calls

Something that would go wrong, like `1 / 0`, is left as it is. The program then
still stops at that line with an explanation.

## 5. Code generator: `codegen.py`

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
python manage.py myth examples/fizzbuzz.myth --wat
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

`wasm.py` writes the result in two ways: the binary format that browsers load,
and the text format for people. It leaves out every function the program doesn't
use.

## 6. Runtime

WebAssembly has numbers and memory, but no text, arrays or printing. Two parts
fill that in:

- `runtime.py` has functions written in WebAssembly that are added to the
  program: handing out memory, joining `SONG`s, showing numbers, checking
  indexes.
- `src/runtime/mythos.mjs` gives the program the four functions it can't do
  without the browser: `echo`, `offer`, `pow` and `fail`.

In the browser, `program.js` runs the module in a worker, so that an endless
loop can't freeze the page. A worker can't wait for you to type. When `OFFER`
has nothing to read, the worker ends, and after your answer the program starts
over with all the answers so far. A program does the same thing every time, so
you don't notice.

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
where a calculation calls a quest, `keep` in `codegen.py` puts that address in
the frame first.

A mistake here would only show when the collector runs at a bad moment.
`test_memory.py` therefore runs every test program again with the collector
running at every chance, and writes over all memory that is given back.

### Copying with GEMINI

`GEMINI(x)` calls `$twin`, which copies a block and then everything the copy
leads to. It writes in front of each original where its copy is. That way
something it meets twice is copied once, and a circle comes to an end. It keeps
its own list of what is left to do instead of calling itself, so a very long
chain of `CHEST`s is no problem.

The top of `runtime.py` explains how values are laid out in memory.

## The formatter: `format.py`

It works on tokens and not on the tree, because the tree has no comments. It
only changes the space between tokens, so it can't change what a program does.

## Limits

- A program can use up to 256 MB at the same time.
- A program stops after showing 10,000 lines.
- A file can be up to 100,000 characters. A project can have 50 files, and
  300,000 characters in all of them together.

## Adding something to the language

As an example, this is what a `DOUBLE(x)` expression would take:

1. `lex.py`: add `"DOUBLE": 'DOUBLE'` to `reserved_words`.
2. `nodes.py`: add a `Double` node.
3. `syn.py`: add a rule `expression : DOUBLE OPPAR expression CLPAR` that builds
   the node.
4. `check.py`: add `expr_Double`, which checks the value and returns the type.
5. `codegen.py`: add `expr_Double`, which writes the instructions.
6. `format.py`: add it to `CALLABLE`, so that no space comes before the `(`.
7. `src/editor/words.mjs`: add it to `WORDS`, for the colors and suggestions.
8. Add tests, use it in `examples/odyssey.myth`, and describe it in
   [language.md](language.md). Tests fail when you forget the example or the
   suggestions.

If it can be written in Mythos, it is easier to add a quest to
`library/basics.myth`.
