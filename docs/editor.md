# The editor

The page has three parts: the list of files, the editor, and the results. Drag
the lines between them to change their size. The button at the right of the tabs
of the results moves them to the bottom of the page and back.

## Files

- **+** in the list of files makes a new one. Other files use it with `SUMMON`
  and its name. The pencil renames a file and the bin deletes it. Library files come with Mythos, and can only be read.
- A file with a triangle in front of it has an `OLYMPUS`, so it can run.
- Closing a tab doesn't delete the file. Click it in the list to open it again.
- **File > Open** adds `.myth` files from your computer, and **Download** saves
  the file you are looking at.
- **Examples** adds a finished program, with the files it needs.

Everything is kept in your browser, also when you close the page. It isn't sent
to anyone else and doesn't follow you to another computer, so download what you
want to keep.

## While you type

- **Suggestions** show words and names that fit. Tab or Enter picks one, Esc
  closes the list. Inside `SUMMON ""` you get the names of your files.
- Something from a file that you didn't summon yet is also in the list. When you
  pick it, the editor writes the `SUMMON` at the top for you.
- **Parameter help** shows what goes between the parentheses of a quest or a
  word like `CHRONO`, with the part you are at in bold.
- **Problems** are underlined, red for errors and yellow for warnings. Point at
  the sign next to the line number to read it. A program with warnings still
  runs.

## Run

**Run** compiles the file you are looking at and then runs it. If it has no
`OLYMPUS`, the program that summons it runs instead. The terminal shows each
[step of the compiler](compiler.md), and then what the program does.

**Compile** only does the first half. Use it to see if a program is right, or to
look at its tokens and its WebAssembly.

The blue lines in the terminal are the calls that the page makes:

| Call | What it does |
| --- | --- |
| `POST /api/lexxer/compile/` | sends your text to the server, which compiles it |
| `WebAssembly.instantiate(wasm, { mythos })` | loads the compiled program in your browser |
| `exports.main()` | starts your `OLYMPUS` |

If you have Mythos itself on your computer, a command can compile a file too:

```
python manage.py myth examples/hello.myth
```

When a program asks for something with `OFFER`, type your answer below its
output and press Enter. **Stop** ends a program that is still running.

The other tabs show the **Problems** in this file and in what it summons, the
**Tokens** that the compiler found, and the **WebAssembly** that it made.

## Guide

The **Guide** menu opens these documents next to your program. **Open in
editor** below an example adds it to your files, so you can run and change it.

## Format

**Format** gives a file tidy spacing and indentation. It never changes what the
program does, and it keeps your comments. A file with a syntax error can't be
formatted.

## Shortcuts

On a Mac, use Cmd in place of Ctrl for the first four.

| Keys | What it does |
| --- | --- |
| Ctrl+Enter, Ctrl+R | run |
| Ctrl+S | save now. It also happens by itself |
| Ctrl+O | open files from your computer |
| Ctrl+/ | turn the line into a comment, and back |
| Shift+Alt+F | format |
| Ctrl+Space | show suggestions |
| Ctrl+Shift+Space | show parameter help |
| F11 | give the editor the whole page, Esc goes back |
