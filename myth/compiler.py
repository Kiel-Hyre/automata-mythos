"""
The whole compiler: source text in, WebAssembly out.

    text -> lex -> tokens -> syn -> tree -> check -> typed tree
      -> optimize -> smaller tree -> codegen -> module

When a program has a SUMMON, the files it asks for go through the same steps
and become part of the tree before it is checked.

Nothing here runs the program, see run.py for that.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
from difflib import get_close_matches
from threading import Lock
from time import perf_counter
from typing import List, Optional

from .check import Checker
from .codegen import CodeGenerator
from .errors import SEMANTIC, SYNTAX, MythError, path_of
from .format import format_tokens
from .lex import MythLexer
from .library import LIBRARY
from .lint import Linter
from .nodes import walk
from .optimize import optimize
from .runtime import MEMORY_SIZE
from .syn import MythSyntax, file_name


@dataclass
class Step:
    """One phase of the compiler, for showing what it did."""
    name: str
    detail: str = ''
    milliseconds: float = 0
    success: bool = True

    def fail(self, errors):
        self.success = False
        self.detail = count(len(errors), 'error')


@dataclass
class Result:
    tokens: List = field(default_factory=list)
    comments: List = field(default_factory=list)
    errors: List[MythError] = field(default_factory=list)
    warnings: List[MythError] = field(default_factory=list)
    steps: List[Step] = field(default_factory=list)
    files: List[str] = field(default_factory=list)
    wasm: Optional[bytes] = None
    wat: Optional[str] = None

    @contextmanager
    def step(self, name):
        step = Step(name)
        self.steps.append(step)
        started = perf_counter()
        try:
            yield step
        except RecursionError:
            self.errors.append(MythError(
                'This program is nested too deeply to compile. Split up its longest '
                'expression or deepest block', SEMANTIC, 1, 1))
        step.milliseconds = (perf_counter() - started) * 1000
        if self.errors:
            step.fail(self.errors)


def count(number, thing):
    return f'{number:,} {thing}' + ('' if number == 1 else 's')


# Building their tables is slow, so there is one lexer and one parser. They
# remember where they are while they read, so only one thread can use them at
# a time.
_lexer = MythLexer()
_syntax = MythSyntax()
_lock = Lock()


def read(source, result, name, files):
    """Lexer and parser, for a file and everything it SUMMONs.

    Returns the trees by file name, the ones that others need first, or None
    after an error.
    """
    with _lock:
        with result.step('Lexer') as step:
            # A skipped character would only cause confusing syntax errors, so
            # the parser doesn't start when there are any errors here.
            tokens = result.tokens = lex(source, name, result)
            result.comments = _lexer.COMMENT_LIST
            step.detail = count(len(tokens), 'token')
        found = {}
        if not result.errors and any(summoned(tokens)):
            with result.step('Summoner') as step:
                summon(name, tokens, files, result, found, [])
                step.detail = 'brought in ' + ', '.join(f'{path_of(file)}' for file in found)
        if result.errors:
            return None
        found[name] = tokens
        with result.step('Parser') as step:
            trees = {}
            for file, tokens in found.items():
                trees[file], errors = _syntax.parse(tokens)
                result.errors += in_file(file, errors)
            if not result.errors:
                nodes = sum(1 for _ in walk(list(trees.values())))
                step.detail = f'syntax tree with {count(nodes, "node")}'
    return None if result.errors else trees


def in_file(name, errors):
    for error in errors:
        error.file = name
    return errors


def lex(source, name, result):
    _lexer.input(source)
    result.errors += in_file(name, _lexer.ERROR_LIST)
    return _lexer.TOKEN_LIST


def summoned(tokens):
    """The names of files after each SUMMON at the top of a file."""
    for word, text in zip(tokens, tokens[1:]):
        if word.type == 'OLYMPUS':
            return
        if word.type == 'SUMMON' and text.type == 'TEXT':
            yield text


def summon(name, tokens, files, result, found, waiting):
    """Find the tokens of every file that ``name`` needs."""
    waiting = waiting + [name]
    for text in summoned(tokens):
        wanted = file_name(text.value)
        source = LIBRARY.get(wanted, files.get(wanted))
        message = None
        folder = [file for file in [*LIBRARY, *files] if file.startswith(wanted + '.')]
        if wanted == name:
            message = "A file can't SUMMON itself"
        elif wanted in waiting:
            message = f'{path_of(wanted)} and {path_of(name)} need each other. Move what both use to a third file'
        elif source is None and folder:
            message = f'{wanted!r} is a folder. Say which file in it, like SUMMON "{folder[0]}";'
        elif source is None:
            close = get_close_matches(wanted, [*files, *LIBRARY], 1)
            message = f"There is no file named '{path_of(wanted)}'" + (
                f'. Did you mean {close[0]!r}?' if close else '')
        if message:
            result.errors.append(MythError(message, SEMANTIC, text.lineno, text.char_line, name))
        elif wanted not in found:
            inner = lex(source, wanted, result)
            summon(wanted, inner, files, result, found, waiting)
            found[wanted] = inner


def join(trees):
    """Put the parts of every file in the tree of the last one, the main file."""
    main = [*trees.values()][-1]
    summons = {}
    for name, tree in trees.items():
        summons[name] = tree.summons
        for part in tree.chests + tree.quests + tree.globals:
            part.file = name
    for kind in ('chests', 'quests', 'globals'):
        setattr(main, kind, [part for tree in trees.values() for part in getattr(tree, kind)])
    return main, summons


def check_source(source, name='main', files=None):
    """Find errors and warnings, without making a program.

    ``files`` has the text of the other files, by the name SUMMON uses.
    """
    return check(source, name, files or {}, runs=False)[1]


def check(source, name, files, runs):
    result = Result()
    trees = read(source, result, name, files)
    if not trees:
        return None, result
    if runs and trees[name].body is None:
        last = result.tokens[-1] if result.tokens else None
        place = (last.lineno, last.char_line + len(last.value)) if last else (1, 1)
        result.errors.append(MythError(
            'The program needs an OLYMPUS |<| ... |>| block', SYNTAX, *place, name))
        result.steps[-1].fail(result.errors)
        return None, result
    with result.step('Checker') as step:
        tree, summons = join(trees)
        # The main file first, that is the one the browser calls file 0
        result.files = [name, *(file for file in trees if file != name)]
        checker = Checker(tree, name, summons, files)
        result.errors = checker.check()
        if not result.errors:
            result.warnings = in_file(name, Linter(checker).lint())
            step.detail = 'names and types fit' + checker.made() + (
                f', {count(len(result.warnings), "warning")}' if result.warnings else '')
    return tree, result


def compile_source(source, name='main', files=None, memory=MEMORY_SIZE):
    """``memory`` is how many bytes the program can use at most."""
    tree, result = check(source, name, files or {}, runs=True)
    if not result.errors:
        with result.step('Optimizer') as step:
            step.detail = optimize(tree)
    if not result.errors:
        with result.step('Code generator') as step:
            module = CodeGenerator(tree, result.files, memory).generate()
            wasm, wat = module.encode(), module.text()
            result.wasm, result.wat = wasm, wat
            step.detail = f'{count(len(wasm), "byte")} of WebAssembly'
    return result


def format_source(source, name='main'):
    """Return ``(tidy source, errors)``. The first is None after an error."""
    errors = Result()
    with _lock:
        tokens, comments = lex(source, name, errors), _lexer.COMMENT_LIST
        if not errors.errors:
            errors.errors = in_file(name, _syntax.parse(tokens)[1])
    return (None if errors.errors else format_tokens(tokens, comments)), errors.errors
