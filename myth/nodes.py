"""
Syntax tree nodes. The parser builds them, the checker fills in the fields
marked "checker", and the code generator reads both.
"""
from dataclasses import dataclass, field, fields
from typing import Any, List, Optional


@dataclass(eq=False)
class Node:
    line: int
    char_line: int
    file = None  # name of the file, only on what stands outside other blocks

    def blocks(self):
        """The lists of statements directly inside this node."""
        found = [body for _, body in getattr(self, 'branches', [])]
        found += [getattr(self, part, None) for part in ('verdict', 'slain', 'body')]
        return [block for block in found if block is not None]


# Expressions. ``type`` is always filled in by the checker.

@dataclass(eq=False)
class Expr(Node):
    type: Any = field(default=None, init=False)


@dataclass(eq=False)
class Num(Expr):
    text: str


@dataclass(eq=False)
class Text(Expr):
    value: str


@dataclass(eq=False)
class Bool(Expr):
    value: bool


@dataclass(eq=False)
class Nothing(Expr):
    """NONE"""


@dataclass(eq=False)
class Name(Expr):
    name: str
    symbol: Any = field(default=None, init=False)  # checker
    quest: Any = field(default=None, init=False)  # checker, when it is the name of a QUEST


@dataclass(eq=False)
class Call(Expr):
    name: str
    args: List[Expr]
    target: Any = field(default=None, init=False)  # checker, the QUEST with this name
    # What holds the QUEST, when that isn't its own name: math.add(2, 3)
    callee: Optional[Expr] = None


@dataclass(eq=False)
class Index(Expr):
    base: Expr
    index: Expr


@dataclass(eq=False)
class Field(Expr):
    base: Expr
    name: str


@dataclass(eq=False)
class Unary(Expr):
    op: str
    operand: Expr


@dataclass(eq=False)
class Binary(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass(eq=False)
class Convert(Expr):
    """Added by the checker where a value changes type by itself."""
    value: Expr


@dataclass(eq=False)
class ArrayLit(Node):
    items: List[Any]  # Expr or ArrayLit


# Declarations

@dataclass(eq=False)
class TypeName(Node):
    name: str


@dataclass(eq=False)
class Var(Node):
    """One name in a declaration such as ``GOLD a = 1, b[3];``"""
    name: str
    dims: List[Optional[Expr]]  # a None size is taken from the literal
    init: Any  # Expr, ArrayLit or None
    type_name: Optional[TypeName] = None
    constant: bool = False
    symbol: Any = field(default=None, init=False)  # checker


@dataclass(eq=False)
class Param(Node):
    type_name: TypeName
    name: str
    dims: int
    symbol: Any = field(default=None, init=False)  # checker


@dataclass(eq=False)
class QuestShape(Node):
    """The type of something that holds a QUEST: ``QUEST<GOLD>``. A parameter
    also says what that QUEST takes: ``QUEST<GOLD> how(GOLD n)``"""
    params: Optional[List[Param]]  # None when its value decides that
    reward: Any  # TypeName, QuestShape or None
    reward_dims: int
    name = 'QUEST'


@dataclass(eq=False)
class Chest(Node):
    name: str
    fields: List[Var]
    info: Any = field(default=None, init=False)  # checker


@dataclass(eq=False)
class Quest(Node):
    name: str
    params: List[Param]
    reward: Optional[TypeName]
    reward_dims: int
    body: Optional[List[Node]]  # None when the computer does it, see library.py
    generics: List[TypeName] = field(default_factory=list)  # the T of show<T>
    info: Any = field(default=None, init=False)  # checker


# Statements

@dataclass(eq=False)
class Declare(Node):
    vars: List[Var]


@dataclass(eq=False)
class Assign(Node):
    target: Expr
    op: Optional[str]  # '+' for +=, None for a plain =
    value: Expr


@dataclass(eq=False)
class ExprStatement(Node):
    value: Expr


@dataclass(eq=False)
class Offer(Node):
    target: Expr


@dataclass(eq=False)
class Echo(Node):
    value: Optional[Expr]


@dataclass(eq=False)
class Trial(Node):
    branches: List[Any]  # (condition, statements) for TRIAL and each RETRIAL
    verdict: Optional[List[Node]]


@dataclass(eq=False)
class Head(Node):
    value: Expr
    body: List[Node]


@dataclass(eq=False)
class Hydra(Node):
    subject: Expr
    heads: List[Head]
    slain: Optional[List[Node]]


@dataclass(eq=False)
class Chrono(Node):
    target: Any  # Var for a new name, Expr for an existing one
    past: Expr
    future: Expr
    day: Optional[Expr]
    body: List[Node]


@dataclass(eq=False)
class Hermes(Node):
    target: Any  # Var for a new name, Expr for an existing one
    source: Expr
    body: List[Node]


@dataclass(eq=False)
class Prophecy(Node):
    condition: Expr
    body: List[Node]


@dataclass(eq=False)
class Jump(Node):
    word: str  # STOP, SKIP or CHOP


@dataclass(eq=False)
class Bestow(Node):
    value: Optional[Expr]


@dataclass(eq=False)
class Olympus(Node):
    """Only made by the linter, to look at the main block like any other."""
    body: List[Node]


@dataclass(eq=False)
class Summon(Node):
    name: str  # of a file, without .myth
    alias: Optional[str] = None  # what comes before the dot: a.hit, std.files.read


@dataclass(eq=False)
class Program(Node):
    """One file. The files it needs are added to it before it is checked."""
    summons: List[Summon]
    chests: List[Chest]
    quests: List[Quest]
    globals: List[Var]
    body: Optional[List[Node]]  # None in a file without OLYMPUS


def copy_of(item):
    """The same tree again, without anything that the checker filled in."""
    if isinstance(item, (list, tuple)):
        return type(item)(copy_of(part) for part in item)
    if not isinstance(item, Node):
        return item
    copy = type(item)(**{f.name: copy_of(getattr(item, f.name)) for f in fields(item) if f.init})
    if hasattr(item, 'file'):
        copy.file = item.file
    return copy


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
