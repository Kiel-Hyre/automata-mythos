# The editor

The page has three parts: the list of files, the editor, and the results. Drag
the lines between them to change their size. The button at the right of the tabs
of the results moves them to the bottom of the page and back.

## Files

- **+** makes a new file. Other files use it with `SUMMON` and its name.
- Type a `/` in the name to put it in a folder, or press the **+** of a folder.
  `tools/dice` is `SUMMON "tools.dice";` in other files.
- Click a folder to open or close it. Drag a file to a folder to move it there.
- The pencil renames a file or a folder, and the bin deletes it. When a file gets
  another name or folder, the `SUMMON`s of your other files change along.
- A file with a triangle in front of it has an `OLYMPUS`, so it can run.
- **Library** files come with Mythos, and can only be read.
- **Saved by programs** has the files that programs made with `std.files`. Click
  one to read, download or delete it.
- Closing a tab doesn't delete the file. Click it in the list to open it again.
- **File > Open** adds `.myth` files from your computer, and **Download** saves
  the file you are looking at. You can also open `.txt`, `.csv` and `.json` files,
  which programs can then read with `std.files`.
- **Examples** adds a finished program, with the files it needs.

Everything is kept in your browser, also when you close the page. The server gets
it to compile and run it, and forgets it after that. It doesn't follow you to
another computer, so download what you want to keep.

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

The first line in the terminal is the command that does the same as the button,
and the blue lines are the calls that the page makes:

| Call | What it does |
| --- | --- |
| `POST /api/lexxer/compile/` | **Compile**: sends your text to the server, which compiles it |
| `POST /api/lexxer/run/` | **Run**: the same, and then it runs the program |
| `node --permission … myth/locked.mjs` | what the server starts for both: a process that can only read the folder `myth`, with the compiler in it |

The steps below those lines are the parts of the compiler, with the time that each
of them took.

When a program asks for something with `OFFER`, type your answer below its
output and press Enter. **Stop** ends a program that is still running.

A program on the page can be busy for 10 seconds, without the time that it waits
for you. It can show 10,000 lines, and have 50 files with 1,000,000 bytes in
them. On your own computer there are no such limits.

The other tabs show the **Problems** in this file and in what it summons, the
**Tokens** that the compiler found, and the **WebAssembly** that it made.

## Commands

You can also type commands in the terminal, below its last line:

```
$ myth hello.myth --run
Hello from Olympus!
```

| Command | What it does |
| --- | --- |
| `myth hello.myth` | compile it, and show the steps |
| `myth hello.myth --run` | compile and run it, and only show what it shows |
| `myth hello.myth --compile --run` | both, like the **Run** button |
| `myth hello.myth --format` | tidy the spacing of the file first |
| `myth hello.myth --wat` | show the WebAssembly |
| `ls` and `ls tools` | show your files, or those in a folder |
| `cat hello.myth` | show what is in a file |
| `clear` | empty the terminal |
| `help` | show these commands |

Tab fills in the rest of a name, the up arrow brings back what you typed before,
and Ctrl+C stops a program. The `myth` command on your own computer works the same
way, only there it also writes the `.wasm` file next to your program.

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
| Ctrl+C | in the terminal: stop the program |
| Ctrl+L | in the terminal: empty it |
| F11 | give the editor the whole page, Esc goes back |
