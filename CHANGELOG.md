# Changes

## 1.0.0

The first version that compiles and runs programs. Before, Mythos only checked
their syntax.

### New

- Programs compile to WebAssembly and run in the browser.
- A terminal, which shows the steps of the compiler, then what `ECHO` shows, and
  asks for input for `OFFER`. **Stop** ends a program that doesn't end by itself.
- Names and types are checked, with suggestions for typing mistakes.
- Safety nets while a program runs. Going past the end of an array or of `GOLD`,
  using `NONE` and dividing by zero stop the program and tell you where.
- Memory that a program no longer uses is given back by itself.
- An optimizer, which works out what is already known before the program runs.
- A `REWARD` can be any type, also a whole array: `REWARD GOLD[]`.
- `SUMMON "name";` splits a program over several files. Every file has its own
  names, so two files can both have a `QUEST hit`.
- `SUMMON "basics";` has `MEASURE`, `LEAST`, `GREATEST`, `ABSOLUTE`, `ROUND`,
  `ROOT`, `TOTAL`, `FIND`, `SORT` and `REPEAT`.
- `GOLD(x)`, `SILVER(x)`, `SONG(x)` and `FATE(x)` turn a value into another type.
- `GEMINI(x)` makes a full copy of a `CHEST` or an array.
- `GOLD b[] = a;` gives an array a second name.
- Operators have an order: `1 + 2 * 3` is 7.
- `BESTOW;` without a value, arrays of any depth, and arrays that take their
  size from their values: `GOLD a[] = {1, 2};`
- `HYDRA` takes any value, not only a name.
- A linter, which warns about programs that run but look wrong.
- A formatter, **Format** or Shift+Alt+F.
- An editor for projects: a list of files, tabs, suggestions, parameter help,
  and parts that you can resize and move.
- A **Guide** in the page, with examples that open in the editor.
- Examples, documentation and tests.

### Fixed

- `%=` never worked.
- Files with Windows line endings gave an error on every line.
- A `CHEST` could not have a `;` before its fields.
- Unclosed blocks and unfinished programs were reported on line 0.
- One missing `;` could cause a list of unrelated errors.
- Opening a file with spaces at the start reported errors in the wrong column.
- The page kept loading forever when the server could not be reached.
- Opening the same file twice in a row did nothing.
- Two visitors compiling at the same time could get each other's errors.
- `ALLOWED_HOSTS` was never read from the environment files.
- Missing files under `/static/` were answered with the page itself.

### Changed

- A comma after the last value, as in `f(1,)`, is now an error.
- A `HEAD` has to end with `CHOP;`. Without statements it shares the next one.
- The site doesn't start without a `SECRET_KEY`. **If you deployed Mythos with
  the key from `production.env`, replace it.** It was public.
- Django 5.2 and Vue CLI 5. Packages that nothing used are gone.
