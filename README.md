# Mythos

A programming language from Greek mythology, with a real compiler. It reads like
C, with safety nets in the places where C lets you fall.

```mythos
QUEST factorial(GOLD n) REWARD GOLD |<|
  TRIAL (n <= 1) |<|
    BESTOW 1;
  |>|
  BESTOW n * factorial(n - 1);
|>|

OLYMPUS |<|
  ECHO("10! = " + factorial(10));
|>|
```

- The compiler is written in Rust and makes WebAssembly. It is not an
  interpreter: it translates your whole program first, and then the program runs.
- Mistakes are explained, with the line. Most of them before the program runs.
- It comes with libraries for files, text, dates, JSON, the internet and more,
  and those are written in Mythos too.
- Use it on your own computer with the `myth` command, or in your browser with an
  editor that has suggestions, a linter and a formatter.

Mythos is made by ArrayIndexOutOfBoundsException, as a project for the Automata
course of Computer Science in PLM. See the [members](members/README.md).

## On your computer

You need [Node.js](https://nodejs.org/) 22.13 or newer, and nothing else. Install
Mythos from the [releases](https://github.com/Kiel-Hyre/automata-mythos/releases):

```
npm install -g https://github.com/Kiel-Hyre/automata-mythos/releases/download/v1.1.0/mythos-1.1.0.tgz
```

Save the program above as `hello.myth`, and then:

```
myth hello.myth --run
```

| Command | What it does |
| --- | --- |
| `myth hello.myth` | compile, and show the steps of the compiler |
| `myth hello.myth --run` | compile and run |
| `myth hello.myth --format` | tidy the spacing |
| `myth hello.myth --wat` | show the WebAssembly |
| `myth --help` | show all of them |

Does PowerShell say that *running scripts is disabled on this system*? Then write
`npm.cmd` instead of `npm`, and `myth.cmd` instead of `myth`.

A program can only use the files in the folder that you run it from. If you trust
it with the rest of your computer, add `--trust`.

## Libraries

`SUMMON` brings one in, and then you call it by its whole name:

```mythos
SUMMON "std.string";
SUMMON "std.math" AS math;

OLYMPUS |<|
  ECHO(std.string.upper("zeus"));     ?? ZEUS
  ECHO(math.floor(math.root(10)));    ?? 3
|>|
```

There are `std.files`, `std.http`, `std.json`, `std.list`, `std.math`, `std.os`,
`std.random`, `std.string` and `std.time`. The
[language guide](docs/language.md#the-libraries) shows what is in them.

A library of your own is a file like any other. This is `tools/dice.myth`:

```mythos
?? tools/dice.myth
SUMMON "std.random";

QUEST roll(GOLD count) REWARD GOLD[] |<|
  GOLD dice[count];
  CHRONO (GOLD i PAST 0 FUTURE count - 1) |<|
    dice[i] = std.random.number(1, 6);
  |>|
  BESTOW dice;
|>|
```

And this is how another program calls it:

```mythos
SUMMON "tools.dice";

OLYMPUS |<|
  HERMES (GOLD die IN tools.dice.roll(2)) |<|
    ECHO("You throw " + die);
  |>|
|>|
```

## Examples

They are in [examples](examples), and in the **Examples** menu of the web page.

| Example | Shows |
| --- | --- |
| `hello`, `fizzbuzz`, `guess`, `sorting` | the first steps |
| `dice` | a game with a library of its own, `tools/dice.myth` |
| `notes` | a to-do list that is kept in a file |
| `weather` | asks a website for the weather, and reads its JSON |
| `calculator`, `quests` | variables that hold a `QUEST` |
| `heroes`, `voyage`, `linked_list` | types of your own |
| `odyssey` | a small game in three files that uses the whole language |

## The web page

You need Node.js 22.13 or newer, Python 3.10 or newer, and Yarn 1. The page is
made with Vue, and Django only passes its calls on to Mythos. Both are in the
folder [web](web):

```
cd web
python -m venv venv
venv\Scripts\activate          # Windows
source venv/bin/activate       # Linux and macOS

pip install -r requirements.txt
yarn
yarn build
```

Copy `development.env` to a new file named `.env`, and start it:

```
python manage.py runserver
```

Open <http://localhost:8000>, pick something from the **Examples** menu and
press **Run**.

## What is where

| Folder | What is in it |
| --- | --- |
| [myth](myth) | Mythos itself: the compiler, the libraries and the `myth` command |
| [web](web) | the web page: Vue in `web/src`, Django in `web/backend` |
| [examples](examples) | programs to start from |
| [docs](docs) | the documentation |

## Documentation

- [Tutorial](docs/tutorial.md): write your first programs
- [Language guide](docs/language.md): everything Mythos can do
- [The editor](docs/editor.md): files, suggestions and shortcuts
- [How the compiler works](docs/compiler.md): from text to WebAssembly
- [Working on Mythos](docs/development.md): set up, test, build and deploy
