"""
The whole compiler: source text in, WebAssembly out.

    text -> lex -> tokens -> syn -> tree -> check -> typed tree -> codegen -> module

Nothing here runs the program. That happens in the browser.
"""
from dataclasses import dataclass, field
from threading import Lock
from typing import List, Optional

from .check import Checker
from .codegen import CodeGenerator
from .errors import SEMANTIC, MythError
from .syn import MythSyntax


@dataclass
class Result:
    tokens: List = field(default_factory=list)
    errors: List[MythError] = field(default_factory=list)
    wasm: Optional[bytes] = None
    wat: Optional[str] = None


# Building the parsing table is slow, so there is one parser. It remembers
# where it is while it reads, so only one thread can use it at a time.
_syntax = MythSyntax()
_syntax_lock = Lock()


def compile_source(source):
    with _syntax_lock:
        tree, tokens, errors = _syntax.parse(source)
    if errors:
        return Result(tokens, errors)
    try:
        errors = Checker(tree).check()
        if errors:
            return Result(tokens, errors)
        module = CodeGenerator(tree).generate()
        return Result(tokens, [], module.encode(), module.text())
    except RecursionError:
        return Result(tokens, [MythError(
            'This program is nested too deeply to compile. Split up its longest '
            'expression or deepest block', SEMANTIC, tree.line, tree.char_line)])
