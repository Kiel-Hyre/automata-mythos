# Working on Mythos

## Set up

You need [Python](https://www.python.org/) 3.10 or newer,
[Node.js](https://nodejs.org/) 18 or newer, and
[Yarn](https://classic.yarnpkg.com/) 1 (`npm install -g yarn`).

**Windows**

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy development.env .env
yarn
```

**Linux and macOS**

```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp development.env .env
yarn
```

On Windows, Git, Yarn and `venv` can fail when the project is in a very deep
folder. Move it to a shorter path, such as `C:\code\automata-mythos`.

## Run it

To use Mythos, build the page once and let Django serve it:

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

```
python manage.py test --parallel
```

The tests compile programs and run them in Node, with the same
`src/runtime/mythos.mjs` the browser uses. Without Node those tests are skipped.

| File | Tests |
| --- | --- |
| `test_run.py` | what programs do |
| `test_errors.py` | what the compiler says about mistakes |
| `test_safety.py` | that a program stops instead of going on with a wrong value |
| `test_summon.py` | programs in several files, and `library/` |
| `test_lint.py` | warnings |
| `test_format.py` | the formatter |
| `test_optimize.py` | that the optimizer changes nothing you can see |
| `test_memory.py` | that memory is given back, and never too early |
| `test_suggest.py` | suggestions and parameter help |
| `test_examples.py` | every program in `examples/` |
| `test_docs.py` | every program in these documents |
| `test_api.py` | the API and the `myth` command |

In the documents, start a block of Mythos with ` ```mythos `. The tests then
compile and run it. When every `ECHO` in it has a comment behind it, they also
check that this is what it shows.

To check a file without opening the page:

```
python manage.py myth examples/hello.myth
```

Add `--format` to tidy the file, or `--wat` to see its WebAssembly.

## Where things are

```
backend/apps/lexxer/
  generate/myth/     the compiler, see compiler.md
  generate/ply/      PLY, the lexer and parser generator
  management/        the myth command
  tests/
  views.py           the API
src/
  runtime/           runs compiled programs in the browser
  editor/            colors, suggestions and parameter help
  components/        the terminal, the tabs, the list of files
  views/             the editor page
  files.js           the project, kept in the browser
examples/            shown in the Examples menu, add yours here
library/             what every program can SUMMON
```

## The API

Each of these takes a `POST` with JSON:

| Address | What it does |
| --- | --- |
| `/api/lexxer/compile/` | compile a program. `/execute/` is its old name |
| `/api/lexxer/check/` | only look for errors and warnings |
| `/api/lexxer/format/` | tidy the spacing |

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

## Branches

| Branch | For |
| --- | --- |
| `feature/<name>/<topic>`, `fix/<name>/<topic>` | one piece of work |
| `release/<version>` | getting a version ready: only fixes and documentation |
| `stable` | the latest version that is ready to use |

Work goes from a feature branch into a release branch, and from there into
`stable`.

## Deploy

`Procfile` starts it on Heroku and similar hosts. Run `yarn build` first, and
then `python manage.py collectstatic`, which adds the files of the admin page to
the build. Set these variables on the host, see `production.env`:

- `SECRET_KEY`: a long random value that is not in the repository
- `DEBUG`: `0`
- `ALLOWED_HOSTS`: the address of the site

## Why webpack is pinned

`resolutions` in `package.json` keeps webpack at 5.97. Vue CLI 5 is no longer
updated, and gives dozens of false warnings with much newer versions.
