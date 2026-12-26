# Working on Mythos

## Set up

You need [Python](https://www.python.org/) 3.10 or newer,
[Node.js](https://nodejs.org/) 22.13 or newer, and
[Yarn](https://classic.yarnpkg.com/) 1 (`npm install -g yarn`). Python is only
for the web page. To change the compiler you also need
[Rust](https://rustup.rs/), see [below](#build-the-compiler).

Mythos itself, in the folder `myth`, needs nothing to be installed. This is for the
web page, in the folder `web`:

**Windows**

```
cd web
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy development.env .env
yarn
```

**Linux and macOS**

```
cd web
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp development.env .env
yarn
```

On Windows, Git, Yarn and `venv` can fail when the project is in a very deep
folder. Move it to a shorter path, such as `C:\code\automata-mythos`.

## Run it

In the folder `web`, build the page once and let Django serve it:

```
yarn build
python manage.py runserver
```

Then open <http://localhost:8000>.

To work on the page, run both servers. The page then reloads when you save.

```
python manage.py runserver
yarn serve
```

Then open <http://localhost:8080>. It passes requests for `/api` on to Django.

## Test it

In the folder `myth`, this tests the compiler, the libraries, the command and all
examples and documents:

```
npm test
```

In the folder `web`, these test the suggestions of the editor and the API of the
page:

```
npm test
python manage.py test
```

This is what each file in `myth/tests/` is for:

| File | Tests |
| --- | --- |
| `run` | what programs do |
| `errors` | what the compiler says about mistakes |
| `safety` | that a program stops instead of going on with a wrong value |
| `summon` | programs in several files |
| `library` | the quests in `library/std/` |
| `lint`, `format` | warnings, and the formatter |
| `optimize` | that the optimizer changes nothing you can see |
| `memory` | that memory is given back, and never too early |
| `stress` | the other programs once more, looking for memory at every chance |
| `computer` | what a program can do to your computer, and every way out that it can't take |
| `page` | the same for programs of the page |
| `nasty` | the worst values for every quest, and programs to choke on |
| `command` | the `myth` command |
| `examples`, `docs` | every program in `examples/` and in these documents |
| `build` | that `compiler.wasm` is made from the Rust code that is here |

In the documents, start a block of Mythos with ` ```mythos `. The tests then
compile and run it. When every `ECHO` in it has a comment behind it, they also
check that this is what it shows.

To try the command without installing it:

```
node myth/bin/myth.mjs examples/hello.myth --run
```

## Build the compiler

`compiler.wasm` is in the repository, so you only need this after a change in
`myth/src/` or `myth/library/`. Get [Rust](https://rustup.rs/), and once:

```
rustup target add wasm32-unknown-unknown
```

And then, in the folder `myth`:

```
node build.mjs
```

### As a program for your computer

The same code can be a normal program, without npm:

```
cargo build --release --manifest-path myth/Cargo.toml
```

This makes `myth/target/release/myth.exe`, or `myth` on Linux and macOS. It is one
file, that you can put anywhere. It compiles by itself, but `--run` still needs
Node.js, to run the WebAssembly.

On Windows, Smart App Control can block a program like this, because nobody signed
it. The `myth` command from npm has no such problem.

## Make a release

1. Change the version in `myth/package.json` and `myth/Cargo.toml`, write what is
   new in `CHANGELOG.md`, and run `node build.mjs`.
2. In the folder `myth`, run `npm pack`. That makes `mythos-1.1.0.tgz`.
3. Make a release on GitHub with the tag `v1.1.0`, and add that file. The install
   command in the [README](../README.md) uses it.

## Where things are

```
myth/                Mythos itself. It knows nothing of the page
  src/               the compiler in Rust, see compiler.md
  library/           what every program can SUMMON, in Mythos
  compiler.wasm      made from those two with build.mjs
  compiler.mjs       calls it
  bin/ cli.mjs       the myth command
  project.mjs        finds the files of a program in a folder
  runner/            runs programs. computer.mjs has what they can do
  locked.mjs         runs one for the page, page.mjs has what it can do
  tests/
web/                 the page. It uses what is in myth/, docs/ and examples/
  src/               the page itself, in Vue
    editor/          colors, suggestions and parameter help
    components/      the terminal, the tabs, the list of files
    views/           the editor page
    files.js         the project, kept in the browser
  backend/           the server, in Django
    apps/lexxer/     the API. It passes everything on to myth/locked.mjs
examples/            shown in the Examples menu, add yours here
docs/                also shown in the Guide of the page
```

## The API

Each of these takes a `POST` with JSON:

| Address | What it does |
| --- | --- |
| `/api/lexxer/compile/` | compile a program. `/execute/` is its old name |
| `/api/lexxer/check/` | only look for errors and warnings |
| `/api/lexxer/format/` | tidy the spacing |
| `/api/lexxer/run/` | compile a program and run it |
| `/api/lexxer/run/<run>/answer/` | answer an `OFFER` of a program that runs |

```
{
  "raw_data": "<source text>",
  "name": "main",
  "files": {"heroes": "<source text of heroes.myth>"}
}
```

`name` and `files` can be left out. They are for `SUMMON`. The answer:

```
{
  "success": true,
  "errors": [{"code": "semantic", "file": "main", "line": 2, "char_line": 6, "message": "..."}],
  "warnings": [],
  "data": {
    "files": ["main", "heroes"],
    "steps": [{"name": "Lexer", "detail": "8 tokens", "milliseconds": 0.1, "success": true}],
    "lexical": [{"type": "GOLD", "value": "GOLD", "description": "reserved word", "lineno": 2, "char_line": 3}],
    "syntax": true,
    "wasm": "<the module, in base64>",
    "wat": "<the module as text>"
  }
}
```

`wasm` and `wat` are `null` when there are errors. The `code` of an error is
`lexical`, `syntax`, `semantic` or `request`, and `warning` for a warning.
`check` has no `data`, and `format` has only `{"formatted": "<source text>"}`.

`run` can also get `"saved": {"notes.txt": "<text>"}`, the files for `std.files`.
It answers bit by bit, with a line of JSON for everything that happens:

```
{"type": "compiled", "run": "<name of the run>", "success": true, ...}
{"type": "echo", "text": "What is your name?"}
{"type": "offer", "saved": {}}
{"type": "echo", "text": "Hi Zoë"}
{"type": "done", "saved": {"notes.txt": "<new text>"}}
```

`compiled` has the same as the answer of `compile`, without `wasm`. After `offer`
the program waits, until you send `{"text": "Zoë"}` to `answer`. `saved` has the
files that changed, with `null` for one that is gone. The last line is `done`, or
`failed` with a `message`, `file`, `line` and `char_line`. Empty lines mean
nothing. A program stops when you close the connection.

## Branches

| Branch | For |
| --- | --- |
| `feature/<name>/<topic>`, `fix/<name>/<topic>` | one piece of work |
| `release/<version>` | getting a version ready: only fixes and documentation |
| `stable` | the latest version that is ready to use |

Work goes from a feature branch into a release branch, and from there into
`stable`.

## Deploy

The host needs the whole repository, because the page uses the folder `myth` too.
In the folder `web`, run `yarn build` first, and then
`python manage.py collectstatic`, which adds the files of the admin page to the
build. `web/Procfile` has the commands that start it, also from the folder `web`.
Heroku only looks for a `Procfile` at the top of the repository, so there you have
to tell it where this one is. Set these variables on the host, see
`web/production.env`:

- `SECRET_KEY`: a long random value that is not in the repository
- `DEBUG`: `0`
- `ALLOWED_HOSTS`: the address of the site

The host also needs Node.js 22.13 or newer, because Django starts it for every
request. The limits for programs are at the end of `web/backend/settings.py`. Every
visitor can make the server work for up to 10 seconds at a time, so put a limit on
the number of requests in front of it, in nginx or at your host.

## Why webpack is pinned

`resolutions` in `web/package.json` keeps webpack at 5.97. Vue CLI 5 is no longer
updated, and gives dozens of false warnings with much newer versions.
