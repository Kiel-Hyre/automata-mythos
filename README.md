# Mythos

A programming language from Greek mythology that compiles to WebAssembly and
runs in your browser. It reads like C, with safety nets in the places where C
lets you fall.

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

- A real compiler: lexer, parser, checker, optimizer and code generator. The
  terminal shows each step.
- Mistakes are explained, with the line. Most of them before the program runs.
- An editor with several files, suggestions, a linter and a formatter.

Mythos is made by ArrayIndexOutOfBoundsException, as a project for the Automata
course of Computer Science in PLM. See the [members](members/README.md).

## Try it

You need Python 3.10 or newer, Node.js 18 or newer, and Yarn 1.

```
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
press **Run**. **odyssey** is a small game that uses every part of the language.

## Documentation

- [Tutorial](docs/tutorial.md): write your first programs
- [Language guide](docs/language.md): everything Mythos can do
- [The editor](docs/editor.md): files, suggestions and shortcuts
- [How the compiler works](docs/compiler.md): from text to WebAssembly
- [Working on Mythos](docs/development.md): set up, test and deploy
