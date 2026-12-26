"""
Syntax tree nodes. The parser builds them, the checker fills in the fields
marked "checker", and the code generator reads both.
"""
from dataclasses import dataclass, field, fields
from typing import Any, List, Optional


@dataclass
class Node:
    line: int
    char_line: int

    def blocks(self):
        """The lists of statements directly inside this node."""
        found = [body for _, body in getattr(self, 'branches', [])]
        found += [getattr(self, part, None) for part in ('verdict', 'slain', 'body')]
        return [block for block in found if block is not None]


# Expressions. ``type`` is always filled in by the checker.

@dataclass
class Expr(Node):
    type: Any = field(default=None, init=False)


@dataclass
class Num(Expr):
    text: str


@dataclass
class Text(Expr):
    value: str


@dataclass
class Bool(Expr):
    value: bool


@dataclass
class Nothing(Expr):
    """NONE"""


@dataclass
class Name(Expr):
    name: str
    symbol: Any = field(default=None, init=False)  # checker


@dataclass
class Call(Expr):
    name: str
    args: List[Expr]
    target: Any = field(default=None, init=False)  # checker


@dataclass
class Index(Expr):
    base: Expr
    index: Expr


@dataclass
class Field(Expr):
    base: Expr
    name: str


@dataclass
class Unary(Expr):
    op: str
    operand: Expr


@dataclass
class Binary(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass
class Convert(Expr):
    """Added by the checker where a value changes type by itself."""
    value: Expr


@dataclass
class ArrayLit(Node):
    items: List[Any]  # Expr or ArrayLit


# Declarations

@dataclass
class TypeName(Node):
    name: str


@dataclass
class Var(Node):
    """One name in a declaration such as ``GOLD a = 1, b[3];``"""
    name: str
    dims: List[Optional[Expr]]  # a None size is taken from the literal
    init: Any  # Expr, ArrayLit or None
    type_name: Optional[TypeName] = None
    constant: bool = False
    symbol: Any = field(default=None, init=False)  # checker


@dataclass
class Param(Node):
    type_name: TypeName
    name: str
    dims: int
    symbol: Any = field(default=None, init=False)  # checker


@dataclass
class Chest(Node):
    name: str
    fields: List[Var]


@dataclass
class Quest(Node):
    name: str
    params: List[Param]
    reward: Optional[TypeName]
    body: List[Node]
    info: Any = field(default=None, init=False)  # checker


# Statements

@dataclass
class Declare(Node):
    vars: List[Var]


@dataclass
class Assign(Node):
    target: Expr
    op: Optional[str]  # '+' for +=, None for a plain =
    value: Expr


@dataclass
class ExprStatement(Node):
    value: Expr


@dataclass
class Offer(Node):
    target: Expr


@dataclass
class Echo(Node):
    value: Optional[Expr]


@dataclass
class Trial(Node):
    branches: List[Any]  # (condition, statements) for TRIAL and each RETRIAL
    verdict: Optional[List[Node]]


@dataclass
class Head(Node):
    value: Expr
    body: List[Node]


@dataclass
class Hydra(Node):
    subject: Expr
    heads: List[Head]
    slain: Optional[List[Node]]


@dataclass
class Chrono(Node):
    target: Any  # Var for a new name, Expr for an existing one
    past: Expr
    future: Expr
    day: Optional[Expr]
    body: List[Node]


@dataclass
class Hermes(Node):
    target: Any  # Var for a new name, Expr for an existing one
    source: Expr
    body: List[Node]


@dataclass
class Prophecy(Node):
    condition: Expr
    body: List[Node]


@dataclass
class Jump(Node):
    word: str  # STOP, SKIP or CHOP


@dataclass
class Bestow(Node):
    value: Optional[Expr]


@dataclass
class Program(Node):
    chests: List[Chest]
    quests: List[Quest]
    globals: List[Var]
    body: List[Node]


def walk(node):
    """Every node in a tree, from top to bottom."""
    waiting = [node]
    while waiting:
        item = waiting.pop()
        if isinstance(item, (list, tuple)):
            waiting.extend(reversed(item))
        elif isinstance(item, Node):
            yield item
            # What the checker filled in points to other parts of the tree
            waiting.extend(getattr(item, f.name) for f in reversed(fields(item)) if f.init)
