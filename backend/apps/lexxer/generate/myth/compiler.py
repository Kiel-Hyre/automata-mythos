"""
The whole compiler: source text in, WebAssembly out.

    text -> lex -> tokens -> syn -> tree -> check -> typed tree -> codegen -> module

Nothing here runs the program. That happens in the browser.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import Lock
from time import perf_counter
from typing import List, Optional

from .check import Checker
from .codegen import CodeGenerator
from .errors import SEMANTIC, MythError
from .format import format_tokens
from .lex import MythLexer
from .lint import Linter
from .nodes import walk
from .syn import MythSyntax


@dataclass
class Step:
    """One phase of the compiler, for showing what it did."""
    name: str
    detail: str = ''
    milliseconds: float = 0
    success: bool = True


@dataclass
class Result:
    tokens: List = field(default_factory=list)
    comments: List = field(default_factory=list)
    errors: List[MythError] = field(default_factory=list)
    warnings: List[MythError] = field(default_factory=list)
    steps: List[Step] = field(default_factory=list)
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
            step.success = False
            step.detail = count(len(self.errors), 'error')


def count(number, thing):
    return f'{number:,} {thing}' + ('' if number == 1 else 's')


# Building their tables is slow, so there is one lexer and one parser. They
# remember where they are while they read, so only one thread can use them at
# a time.
_lexer = MythLexer()
_syntax = MythSyntax()
_lock = Lock()


def read(source, result):
    """Lexer and parser. Returns the tree, or None after an error."""
    tree = None
    with _lock:
        with result.step('Lexer') as step:
            _lexer.input(source)
            result.tokens = _lexer.TOKEN_LIST
            result.comments = _lexer.COMMENT_LIST
            # A skipped character would only cause confusing syntax errors, so
            # the parser doesn't start when there are any errors here.
            result.errors = _lexer.ERROR_LIST
            step.detail = count(len(result.tokens), 'token')
        if not result.errors:
            with result.step('Parser') as step:
                tree, result.errors = _syntax.parse(result.tokens)
                if tree:
                    step.detail = f'syntax tree with {count(sum(1 for _ in walk(tree)), "node")}'
    return tree


def check_source(source):
    """Find errors and warnings, without making a program."""
    result = Result()
    tree = read(source, result)
    if tree:
        with result.step('Checker') as step:
            checker = Checker(tree)
            result.errors = checker.check()
            if not result.errors:
                result.warnings = Linter(checker).lint()
                step.detail = 'names and types fit' + (
                    f', {count(len(result.warnings), "warning")}' if result.warnings else '')
    return tree, result


def compile_source(source):
    tree, result = check_source(source)
    if not result.errors:
        with result.step('Code generator') as step:
            module = CodeGenerator(tree).generate()
            wasm, wat = module.encode(), module.text()
            result.wasm, result.wat = wasm, wat
            step.detail = f'{count(len(wasm), "byte")} of WebAssembly'
    return result


def format_source(source):
    """Return ``(tidy source, errors)``. The first is None after an error."""
    result = Result()
    if not read(source, result):
        return None, result.errors
    return format_tokens(result.tokens, result.comments), []
