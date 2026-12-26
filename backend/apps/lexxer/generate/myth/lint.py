"""
Linter: points out programs that run, but probably don't do what was meant.
"""
from . import nodes as n
from .check import constant_number, has_jump, never_ends
from .datatypes import FATE, GOLD
from .errors import WARNING, MythError

LOOPS = (n.Chrono, n.Hermes, n.Prophecy)


class Linter:

    def __init__(self, checker):
        self.checker = checker
        self.warnings = []

    def warn(self, node, message):
        self.warnings.append(MythError(message, WARNING, node.line, node.char_line))

    def lint(self):
        """Return the warnings for a program that the checker found no errors in."""
        name, program = self.checker.name, self.checker.program
        self.lint_names()
        self.lint_summons()
        parts = [part for part in program.chests + program.quests + program.globals
            if part.file == name]
        for node in n.walk(parts + [n.Olympus(0, 0, program.body or [])]):
            for block in node.blocks():
                self.lint_block(block)
            rule = getattr(self, 'lint_' + type(node).__name__, None)
            if rule:
                rule(node)
        self.warnings.sort(key=lambda w: (w.line, w.char_line))
        return self.warnings

    def lint_names(self):
        checker = self.checker
        # In a file without OLYMPUS, the outside parts are for other files
        shared = checker.program.body is None
        for symbol in checker.symbols:
            if symbol.file != checker.name or (shared and symbol.is_global):
                continue
            if symbol.hides:
                where = f'from line {symbol.hides.node.line}' if symbol.hides.file == symbol.file \
                    else f'in {symbol.hides.file}.myth'
                self.warn(symbol.node, f'{symbol.name!r} hides the one {where}. '
                    'Give one of them another name')
            # A loop that only repeats something doesn't need its name
            if symbol.reads or symbol.is_loop or symbol.name.startswith('_'):
                continue
            if symbol.writes:
                self.warn(symbol.node, f'{symbol.name!r} is given values that are never used')
            else:
                self.warn(symbol.node, f'{symbol.name!r} is never used')
        for quest in checker.program.quests:
            if quest.file == checker.name and not shared and not quest.info.is_called:
                self.warn(quest, f'{quest.name!r} is never called')
        for chest in checker.program.chests:
            if chest.file == checker.name and not shared and chest.name not in checker.used_chests:
                self.warn(chest, f'{chest.name!r} is never used')

    def lint_summons(self):
        seen = set()
        for summon in self.checker.program.summons:
            if summon.name in seen:
                self.warn(summon, f'{summon.name}.myth is already summoned')
            elif (self.checker.name, summon.name) not in self.checker.used_files:
                self.warn(summon, f'Nothing from {summon.name}.myth is used')
            seen.add(summon.name)

    def lint_block(self, block):
        for statement, after in zip(block, block[1:]):
            if isinstance(statement, n.Jump) or never_ends(statement):
                # BESTOW x; CHOP; is a fair way to end a HEAD
                if not (isinstance(after, n.Jump) and after.word == 'CHOP'):
                    self.warn(after, 'This can never run, because the program '
                        f'never gets past line {statement.line}')
                break

    def lint_ExprStatement(self, node):
        if not isinstance(node.value, n.Call):
            tip = ". Did you mean '='?" if getattr(node.value, 'op', '') == '==' else ''
            self.warn(node, f'This value is not used for anything{tip}')

    def lint_Assign(self, node):
        target, value = node.target, node.value
        if not node.op and isinstance(target, n.Name) and isinstance(value, n.Name):
            if target.symbol is value.symbol:
                self.warn(node, f'This gives {target.name!r} the value it already has')

    def lint_Trial(self, node):
        for test, body in node.branches:
            if isinstance(test, n.Bool):
                self.warn(test, f'This condition is always {word(test)}')
            if not body:
                self.warn(test, 'Nothing happens when this condition is BLESSED')

    def lint_loop(self, node):
        if not node.body:
            self.warn(node, 'This loop is empty')

    lint_Chrono = lint_Hermes = lint_loop

    def lint_Prophecy(self, node):
        self.lint_loop(node)
        if not isinstance(node.condition, n.Bool):
            return
        if not node.condition.value:
            self.warn(node.condition, 'This loop never runs')
        elif not has_jump(node.body, 'STOP') and not any(
                isinstance(inner, n.Bestow) for inner in n.walk(node.body)):
            self.warn(node.condition, 'This loop never ends. Use STOP to leave it')

    def lint_Hydra(self, node):
        seen = {}
        for i, head in enumerate(node.heads):
            value = literal(head.value)
            if value in seen:
                self.warn(head, f'This HEAD never runs first, line {seen[value]} has the same value')
            elif value is not None:
                seen[value] = head.line
            is_last = i == len(node.heads) - 1 and node.slain is None
            if head.body and not is_last and not leaves(head.body):
                self.warn(head, 'This HEAD has no CHOP at its end, so the next one runs too')
        covers_all = node.subject.type is FATE and len(seen) == 2
        if node.slain is None and not covers_all:
            self.warn(node, 'Nothing happens when no HEAD fits. Add SLAIN to say what should')

    def lint_Index(self, node):
        index, base = constant_number(node.index), node.base
        if index is None:
            return
        if index < 0:
            self.warn(node.index, 'There are no items below 0, so this always fails')
        # An array only keeps its size as long as the name keeps its array
        elif isinstance(base, n.Name) and not base.symbol.writes:
            dims = getattr(base.symbol.node, 'dims', None)
            size = constant_number(dims[0]) if isinstance(dims, list) and dims else None
            if size is not None and index >= size:
                self.warn(node.index, f'{base.name!r} has {size:.0f} items, counted from 0, '
                    f'so there is no item {index:.0f}')

    def lint_Binary(self, node):
        if node.op in '/%' and isinstance(node.right, n.Num) and float(node.right.text) == 0:
            self.warn(node, 'This always divides by zero')

    def lint_Convert(self, node):
        value = node.value
        if isinstance(value, n.Binary) and value.op == '/' and value.type is GOLD:
            # Converted to SILVER, or to SONG where dropping decimals is plain to see
            if node.type.name == 'SILVER':
                self.warn(value, 'Both sides are GOLD, so this drops the decimals before '
                    'it becomes SILVER. Use toSilver(...) on one side to keep them')


def word(node):
    return 'BLESSED' if node.value else 'CURSED'


def literal(node):
    if isinstance(node, n.Num):
        return float(node.text)
    return (type(node), node.value) if isinstance(node, (n.Text, n.Bool)) else None


def leaves(block):
    """True when a block always ends in CHOP, STOP, SKIP or BESTOW."""
    return any(
        isinstance(s, n.Jump) or never_ends(s) or (
            isinstance(s, n.Trial) and s.verdict is not None
            and all(leaves(inner) for inner in s.blocks()))
        for s in block)
