"""
Optimizer: makes a checked tree smaller, without changing what it does.

It works out what can be known before the program runs (``2 * 3`` is always
``6``), fills in each PANDORA with its value, and leaves out what can never
run. Something that would go wrong is left as it is, so that the program still
stops at that line with a good explanation.
"""
import math
import operator
from dataclasses import fields

from . import nodes as n
from .datatypes import FATE, GOLD, PRIMITIVES, SILVER, SONG

COMPARE = {'==': operator.eq, '!=': operator.ne, '<': operator.lt, '>': operator.gt,
    '<=': operator.le, '>=': operator.ge}


def optimize(program):
    """Improve the tree in place, and return what was done as text."""
    return Optimizer().run(program)


class Optimizer:

    def __init__(self):
        self.constants = {}  # Symbol of a PANDORA -> its value, as a node
        self.known = 0  # values worked out
        self.dead = 0  # statements that can never run

    def run(self, program):
        # In this order, so that a PANDORA comes before everything that uses it
        for part in ('globals', 'chests', 'quests', 'body'):
            setattr(program, part, self.improve(getattr(program, part)))
        program.globals = self.not_filled_in(program.globals)

        used = used_quests(program)
        unused = len(program.quests) - len(used)
        program.quests = used

        done = [f'{number} {thing if number == 1 else thing + "s"} {what}' for number, thing, what in (
            (self.known, 'value', 'worked out'),
            (self.dead, 'statement', 'that can never run left out'),
            (unused, 'unused QUEST', 'left out')) if number]
        return ', '.join(done) or 'nothing to improve'

    def improve(self, item):
        """Return what should take the place of a node, or of a list of them."""
        if isinstance(item, tuple):
            return tuple(self.improve(part) for part in item)
        if isinstance(item, list):
            return self.improve_list(item)
        if not isinstance(item, n.Node):
            return item
        for field in fields(item):
            if field.init:
                setattr(item, field.name, self.improve(getattr(item, field.name)))
        after = getattr(self, 'after_' + type(item).__name__, None)
        return after(item) if after else item

    def improve_list(self, items):
        found = []
        for index, item in enumerate(items):
            better = self.improve(item)
            found += better if isinstance(better, list) else [better]
            if found and isinstance(found[-1], (n.Jump, n.Bestow)):
                self.dead += len(items) - index - 1
                break
        return found

    # Statements. A list means that those take the place of this one

    def after_Trial(self, node):
        branches = []
        for index, (test, body) in enumerate(node.branches):
            if not isinstance(test, n.Bool):
                branches.append((test, body))
            elif test.value:
                # Always BLESSED, so nothing after this one is ever tried
                rest = [body for _, body in node.branches[index + 1:]] + [node.verdict or []]
                self.dead += sum(map(len, rest))
                node.verdict = body
                break
            else:
                self.dead += len(body)
        node.branches = branches
        return node if branches else node.verdict or []

    def after_Prophecy(self, node):
        if isinstance(node.condition, n.Bool) and not node.condition.value:
            self.dead += 1
            return []
        return node

    def after_Declare(self, node):
        node.vars = self.not_filled_in(node.vars)
        return node if node.vars else []

    def after_Var(self, node):
        is_simple = node.symbol and node.symbol.type in PRIMITIVES.values()
        if node.constant and is_simple and value_of(node.init) is not None:
            self.constants[node.symbol] = node.init
        return node

    def not_filled_in(self, vars):
        """Leave out each PANDORA that is nowhere any more."""
        return [var for var in vars if var.symbol not in self.constants]

    # Expressions

    def after_Name(self, node):
        known = self.constants.get(node.symbol)
        return self.known_as(node, value_of(known)) if known else node

    def after_Unary(self, node):
        value = value_of(node.operand)
        if value is None:
            return node
        if node.op == 'NOT':
            return self.known_as(node, not value)
        if not fits(-value):
            return node
        self.known -= isinstance(node.operand, n.Num)  # -5 is only how you write it
        return self.known_as(node, -value)

    def after_Binary(self, node):
        left, right = value_of(node.left), value_of(node.right)
        if node.op in ('AND', 'OR') and left is not None:
            # Either the left side decides it, or only the right one does
            self.known += 1
            return node.left if left == (node.op == 'OR') else node.right
        if left is None or right is None:
            return node
        return self.known_as(node, calculate(node.op, left, right))

    def after_Convert(self, node):
        return self.known_as(node, convert(node.value, node.type))

    def after_Call(self, node):
        value = None
        if not node.target and node.name in PRIMITIVES:
            value = convert(node.args[0], node.type)
        elif node.name == 'ORACLE' and isinstance(node.args[0], (n.Name, n.Text, n.Num, n.Bool)):
            return self.known_as(node, str(node.args[0].type))
        elif not (node.target or node.callee) and node.name == 'MEASURE' and isinstance(node.args[0], n.Text):
            value = len(node.args[0].value)
        return self.known_as(node, value)

    def known_as(self, node, value):
        """The node for a value, or the old one when the value isn't known."""
        if value is None:
            return node
        self.known += 1
        kind = {FATE: n.Bool, SONG: n.Text}.get(node.type, n.Num)
        text = repr(value) if kind is n.Num else value
        literal = kind(node.line, node.char_line, text)
        literal.type = node.type
        return literal


def value_of(node):
    """What a node always is, or None when only the program can tell."""
    if isinstance(node, n.Num):
        return int(node.text) if node.type is GOLD else float(node.text)
    return node.value if isinstance(node, (n.Text, n.Bool)) else None


def fits(value):
    if isinstance(value, float):
        return math.isfinite(value)
    return -2 ** 63 <= value < 2 ** 63


def calculate(op, a, b):
    """The same answer as the program would get, or None when that stops it."""
    if op in COMPARE:
        if isinstance(a, str):
            a, b = a.encode(), b.encode()
        return COMPARE[op](a, b)
    if isinstance(a, str):
        return a + b
    value = None
    if op in '+-*':
        value = {'+': operator.add, '-': operator.sub, '*': operator.mul}[op](a, b)
    elif op in '/%' and b != 0:
        value = a / b if isinstance(a, float) else abs(a) // abs(b) * (-1 if a * b < 0 else 1)
        if op == '%' and fits(value):
            value = a - math.trunc(value) * b
    elif op == '^' and isinstance(a, int) and (0 <= b < 64 or b > 0 and abs(a) < 2):
        # Browsers may round the last digit of a SILVER in their own way
        value = a ** b
    return value if value is not None and fits(value) else None


def convert(node, wanted):
    value = value_of(node)
    if value is None or node.type is wanted:
        return value
    if wanted is SONG and node.type is GOLD:
        return str(value)
    if wanted is SONG and node.type is FATE:
        return 'BLESSED' if value else 'CURSED'
    if wanted is SILVER and node.type is GOLD:
        return float(value)
    if wanted is GOLD and node.type is SILVER and abs(value) < 2 ** 63:
        return math.trunc(value)
    return None


def used_quests(program):
    """The QUESTs that can run at all, starting from OLYMPUS."""
    used, waiting = set(), [program.globals, program.chests, program.body]
    while waiting:
        for node in n.walk(waiting.pop()):
            # It is called here, or put in a variable that can call it later
            quest = getattr(node, 'target' if isinstance(node, n.Call) else 'quest', None)
            if isinstance(node, (n.Call, n.Name)) and quest and quest.node not in used:
                used.add(quest.node)
                waiting.append(quest.node.body)
    return [quest for quest in program.quests if quest in used]
