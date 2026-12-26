"""
Checker: gives every name and value in the syntax tree a meaning and a type,
and reports programs that are well formed but don't make sense.
"""
import re
from difflib import get_close_matches
from itertools import zip_longest

from . import nodes as n
from .errors import SEMANTIC, MythError, path_of
from .library import BASICS, FOLDER_QUESTS, LIBRARY, NATIVE, QUESTS
from .datatypes import (
    FATE, GOLD, NONE, NOTHING, PRIMITIVES, SILVER, SONG, UNKNOWN,
    ArrayType, ChestType, FieldInfo, QuestType, array_of, innermost
)

MAX_GOLD = 2 ** 63 - 1
MAX_COPIES = 50  # of one QUEST with a <T>
NUMBERS = (GOLD, SILVER)

BUILT_IN = 'built in'  # instead of the node of a QUEST, for the ones in NATIVE

# GOLD(x) and the others, with what they can convert
CONVERSIONS = {
    GOLD: (SONG, GOLD, SILVER),
    SILVER: (SONG, GOLD, SILVER),
    SONG: (SONG, GOLD, SILVER, FATE),
    FATE: (SONG, FATE),
}


class Symbol:
    """A variable, parameter or constant."""

    def __init__(self, node, type, file, constant=False, is_global=False):
        self.name = node.name
        self.node = node
        self.type = type
        self.constant = constant
        self.is_global = is_global
        self.file = file
        self.is_counted = False  # by the CHRONO that declares it
        # For the linter
        self.hides = None  # the Symbol of an outer block with this name
        self.reads = 0
        self.writes = 0
        self.is_loop = False


class QuestInfo:
    def __init__(self, node, type):
        self.name = node.name
        self.node = node
        self.type = type
        self.params = type.params
        self.reward = type.reward
        self.is_called = False
        # For a QUEST with a <T>, which is copied for each type that T gets
        self.generics = [name.name for name in node.generics]
        self.copies = {}  # types -> the QuestInfo of that copy
        self.bound = {}  # for a copy: T -> its type
        self.origin = self  # for a copy: what it was copied from
        self.asked = None  # for a copy: (file, line) of the first call that needs it


class Checker:

    """
    Checks a program with everything it SUMMONs. ``program`` has the parts of
    every file, and ``summons`` has each SUMMON by the file it is in. ``files``
    has the text of the whole project, for telling where something is.
    """

    def __init__(self, program, name='main', summons=None, files=None):
        self.program = program
        self.name = name
        summons = summons or {name: []}
        self.summons = {file: {s.name for s in asked} for file, asked in summons.items()}
        # Without AS, everything in a file can be used by its own name
        self.opened = {file: {s.name for s in asked if not s.alias} for file, asked in summons.items()}
        self.aliases = {  # when two have the same short name, the first one keeps it
            file: {s.alias: s for s in reversed(asked) if s.alias} for file, asked in summons.items()}
        self.asked = summons
        self.project = files or {}
        self.file = name  # the one being checked
        self.ERROR_LIST = []
        # What stands outside every block: name -> {file: its node}
        self.places = {}
        self.types = {}  # TypeName -> the type it turned out to be
        self.scopes = []  # the names inside each block around this place
        self.quest = None  # the QUEST being checked, None in OLYMPUS
        self.bound = {}  # what each T means in it
        self.copy = None  # the QuestInfo of the copy being checked
        self.waiting = []  # copies that still have to be checked
        self.written = program.quests  # without any copies, for the linter
        self.inside = []  # enclosing 'loop' and 'hydra' blocks
        self.quest_fits = None  # a Name that can stand for a QUEST, see quest_or
        self.kept = []  # each QuestInfo that a variable can hold
        self.given = []  # (position, value, QuestType, file) of what is given to those
        # Where a CHEST or an array gets another name, see check_pandoras
        self.handed = []  # (what owns it, what gets it, node)
        self.changed = {}  # what owns it -> the node that changes something in it
        # For the linter
        self.symbols = []
        self.used_chests = set()
        self.used_files = set()  # (file, a file it needed something from)

    def error(self, node, message):
        if self.copy:
            # A mistake for every type was already found without a copy
            place = self.file, node.line, node.char_line
            if any((e.file, e.line, e.char_line) == place for e in self.ERROR_LIST):
                return UNKNOWN
            file, line = self.copy.asked
            where = f'line {line}' + ('' if file == self.file else f' in {path_of(file)}')
            types = ' and '.join(f'{name} is {type}' for name, type in self.copy.bound.items()
                if len(str(type)) < 50) or 'with this type'
            message += f' ({types} here, because of {where})'
        self.ERROR_LIST.append(
            MythError(message, SEMANTIC, node.line, node.char_line, self.file))
        return UNKNOWN

    # Program

    def check(self):
        program = self.program
        files = list(self.summons)
        everything = program.chests + program.quests + program.globals
        for node in sorted(everything, key=lambda node: (
                files.index(node.file), node.line, node.char_line)):
            self.file = node.file
            other = self.places.setdefault(node.name, {}).setdefault(node.file, node)
            if other is not node:
                self.error(node, f'{node.name!r} is already declared on line {other.line}')
            self.check_new_name(node)
        for self.file, asked in self.asked.items():
            for summon in asked:
                first = self.aliases[self.file].get(summon.alias, summon)
                if first.name != summon.name:
                    self.error(summon, f'{summon.alias!r} already stands for {path_of(first.name)}')
        if BASICS in files:
            for name in NATIVE:
                self.places.setdefault(name, {})[BASICS] = BUILT_IN

        names = [chest.name for chest in program.chests]
        for chest in program.chests:
            is_only = names.count(chest.name) == 1
            chest.info = ChestType(chest, chest.name if is_only else f'{chest.name} ({path_of(chest.file)})')
        for quest in program.quests:
            self.file = quest.file
            self.check_generics(quest)
            quest.source = n.copy_of(quest) if quest.generics else None
            self.bound = {name.name: UNKNOWN for name in quest.generics}
            quest.info = QuestInfo(quest, self.quest_type(quest))
            self.bound = {}
        used_by_quests = set(self.used_chests)
        for chest in program.chests:
            self.file = chest.file
            self.declare_fields(chest)
        used = [(chest.info, innermost(field.type))
            for chest in program.chests for field in chest.info.fields.values()]
        self.used_chests = used_by_quests | {inner for type, inner in used if inner is not type}
        self.check_endless_chests()

        # In order, so a global can only use the ones written above it.
        for var in program.globals:
            self.file = var.file
            self.declare(var)
        for chest in program.chests:
            self.file = chest.file
            for var in chest.fields:
                if var.type_name.name != 'QUEST':
                    self.check_init(var, self.var_type(var))
                    self.hand_over(var.init, var)
        for quest in program.quests:
            # With a <T>, this finds what is wrong whatever T is
            self.file = quest.file
            self.bound = {name.name: UNKNOWN for name in quest.generics}
            self.check_quest(quest)
        self.file, self.quest, self.bound = self.name, None, {}
        self.check_block(program.body or [])
        while self.waiting:
            self.copy = self.waiting.pop(0)
            self.file, self.bound = self.copy.node.file, self.copy.bound
            self.check_quest(self.copy.node)
        self.copy, self.quest, self.bound = None, None, {}
        program.quests = [quest for quest in self.written if not quest.generics] + [
            copy.node for quest in self.written for copy in quest.info.copies.values()]
        self.check_pandoras()

        self.ERROR_LIST.sort(key=lambda e: (files.index(e.file), e.line, e.char_line))
        return self.ERROR_LIST

    def declare_fields(self, chest):
        type = chest.info
        for var in chest.fields:
            self.check_new_name(var, 'field')
            field_type = self.kept_quest(var, 'field') if var.type_name.name == 'QUEST' else self.var_type(var)
            if var.name in type.fields:
                self.error(var, f"{chest.name} already has a field named {var.name!r}")
                continue
            type.fields[var.name] = FieldInfo(var, field_type)
        type.place_fields()

    def check_endless_chests(self):
        """A CHEST that builds itself inside itself would never finish."""
        def needs(type):
            for field in type.fields.values():
                inner, init = innermost(field.type), field.var.init
                if isinstance(inner, ChestType) and (init is None or isinstance(init, n.ArrayLit)):
                    yield field.var, inner

        def reaches(start, goal, seen):
            return start is goal or any(
                reaches(inner, goal, seen | {start})
                for _, inner in needs(start) if start not in seen)

        for chest in self.program.chests:
            self.file, type = chest.file, chest.info
            for var, inner in needs(type):
                if reaches(inner, type, frozenset()):
                    self.error(var, f'{type.name} would contain itself forever. Start it '
                        f'empty instead: {var.type_name.name} {var.name} = NONE;')

    # A PANDORA can't change, and not under another name either

    def owner(self, node):
        """The variable or PANDORA field that a CHEST or an array came from."""
        while isinstance(node, (n.Field, n.Index)):
            if isinstance(node, n.Field) and isinstance(node.base.type, ChestType):
                field = node.base.type.fields.get(node.name)
                if field and field.constant:
                    return field.var
            node = node.base
        return node.symbol and node.symbol.node if isinstance(node, n.Name) else None

    def hand_over(self, value, target):
        """Remember that ``target`` is now another way to reach ``value``."""
        if isinstance(value, n.ArrayLit):
            for item in value.items:
                self.hand_over(item, target)
        elif isinstance(value, n.Expr) and isinstance(value.type, (ArrayType, ChestType)):
            if isinstance(target, n.Name):
                target = target.symbol and target.symbol.node
            elif not isinstance(target, (n.Var, n.Param)):
                target = None  # out of sight from here on
            owner = self.owner(value)
            if owner:
                self.handed.append((owner, target, value, self.file))

    def check_pandoras(self):
        # A variable can hold any QUEST that fits, so look at all of those
        for position, value, type, self.file in self.given:
            for quest in self.kept:
                if quest.type == type:
                    self.hand_over(value, quest.node.params[position])
        # A change through one name is a change for every name it came from.
        found = True
        while found:
            found = False
            for owner, target, value, _ in self.handed:
                if owner not in self.changed and (target is None or target in self.changed):
                    self.changed[owner] = value
                    found = True
        for owner, target, value, self.file in self.handed:
            if not getattr(owner, 'constant', False) or getattr(target, 'constant', False):
                continue
            if target is None:
                self.error(value, f"{owner.name!r} is a PANDORA, so it can't be stored or "
                    'given back where something else could change it')
            elif target in self.changed:
                self.error(value, f"{owner.name!r} is a PANDORA and can't be changed, but "
                    f'{target.name!r} is changed on line {self.changed[target].line}')
        self.file = self.name

    # A QUEST with a <T>

    def check_generics(self, quest):
        inside = {name.name for name in n.walk(quest.params) if isinstance(name, n.TypeName)}
        seen = set()
        for name in quest.generics:
            files = self.places.get(name.name, ())
            if name.name in seen or self.file in files or self.opened[self.file].intersection(files):
                self.error(name, f'{name.name!r} already means something else here. Use a new name, like T')
            elif name.name not in inside:
                self.error(name, f'What {name.name} is comes from the values you give, so a parameter '
                    f'needs it too, like {quest.name}<{name.name}>({name.name} x)')
            seen.add(name.name)

    def copy_for(self, node, quest, args):
        """The copy of a QUEST with a <T> that fits these values."""
        bound = {}
        for param, found in zip(quest.node.params, args):
            self.bind(param.type_name, param.dims, found, quest.generics, bound)
        if UNKNOWN in args or UNKNOWN in bound.values():
            return None
        for param, arg, found in zip(quest.node.params, node.args, args):
            names = [name.name for name in n.walk(param.type_name) if isinstance(name, n.TypeName)]
            missing = next((name for name in names if name in quest.generics and name not in bound), None)
            if missing and found is NOTHING:
                self.error(arg, f'{arg.name} has no REWARD, so it has no value to use')
            elif missing and found is NONE:
                self.error(arg, f'NONE can be any CHEST, so it does not say what {missing} is')
            elif missing:
                shape = 'a QUEST' if param.type_name.name == 'QUEST' else f"{missing}{'[]' * param.dims}"
                self.error(arg, f'{param.name!r} of {node.name} needs {shape} but got {found}')
            if missing:
                return None
        if len(bound) < len(quest.generics):
            return None  # one that no parameter has, see check_generics
        types = tuple(bound[name] for name in quest.generics)
        if types not in quest.copies:
            if len(quest.copies) == MAX_COPIES:
                self.error(node, f'{node.name} would need a copy for more than {MAX_COPIES} types. '
                    'Does it call itself with another type every time?')
                return None
            copy = n.copy_of(quest.node.source)
            copy.generics = []
            around = self.file, self.bound
            self.file, self.bound = copy.file, dict(zip(quest.generics, types))
            info = copy.info = quest.copies[types] = QuestInfo(copy, self.quest_type(copy))
            info.bound, info.origin, info.asked = self.bound, quest, (around[0], node.line)
            self.file, self.bound = around
            self.waiting.append(info)
        return quest.copies[types]

    def bind(self, type_name, dims, found, names, bound):
        """Work out what each T is, by putting a parameter next to its value."""
        for _ in range(dims):
            if found is not UNKNOWN:
                if not isinstance(found, ArrayType):
                    return
                found = found.item
        if isinstance(type_name, n.QuestShape):
            if isinstance(found, QuestType) and len(found.params) == len(type_name.params):
                for param, its in zip(type_name.params, found.params):
                    self.bind(param.type_name, param.dims, its, names, bound)
                if type_name.reward:
                    self.bind(type_name.reward, type_name.reward_dims, found.reward, names, bound)
        elif type_name.name in names and found not in (NONE, NOTHING):
            bound.setdefault(type_name.name, found)

    def made(self):
        """What to tell about the copies."""
        copies = sum(len(quest.info.copies) for quest in self.written)
        return f", {copies} cop{'y' if copies == 1 else 'ies'} made for a <T>" if copies else ''

    def settled(self, test):
        """BLESSED or CURSED, when the type that T has in this copy decides it:
        ``ORACLE(x) == "GOLD"``"""
        if not self.copy:
            return None
        if isinstance(test, n.Unary) and test.op == 'NOT':
            inner = self.settled(test.operand)
            return None if inner is None else not inner
        if not isinstance(test, n.Binary):
            return None
        if test.op in ('AND', 'OR'):
            left, right = self.settled(test.left), self.settled(test.right)
            decides = test.op == 'OR'
            if left is decides or right is decides:
                return decides
            return None if None in (left, right) else not decides
        left, right = type_shown(test.left), type_shown(test.right)
        if test.op not in ('==', '!=') or None in (left, right):
            return None
        return (left == right) == (test.op == '==')

    def param_type(self, param):
        return array_of(self.type_from(param.type_name), param.dims)

    def check_quest(self, quest):
        self.quest = quest.info
        self.scopes.append({})
        for param, type in zip(quest.params, self.quest.params):
            param.symbol = self.add_symbol(param, type)
        if quest.body is None:
            for param in quest.params:
                param.symbol.reads += 1  # by the computer
            self.scopes.pop()
            if quest.file not in LIBRARY:
                self.error(quest, f'Say what {quest.name} does in a block after it: |<| ... |>|')
            return
        self.check_block(quest.body, scope=False)
        self.scopes.pop()
        if self.quest.reward is not NOTHING and not always_bestows(quest.body):
            of = '' if self.quest.reward is UNKNOWN else f' of {self.quest.reward}'
            self.error(quest, f'{quest.name} promises a REWARD{of}, '
                'but can reach its end without a BESTOW')

    # Names and types

    def outside(self, node):
        """What a name that is outside every block means in this file: the one
        in the file itself, or else the one in a file that it SUMMONs."""
        alias, _, name = node.name.rpartition('.')
        if alias:
            return self.outside_as(node, alias, name)
        places = self.places.get(node.name, {})
        if self.file in places:
            return places[self.file]
        near = [file for file in places if file in self.opened[self.file]]
        if len(near) > 1:
            return self.error(node, f'{node.name!r} is in {path_of(near[0])} and in {path_of(near[1])}, '
                f'so it could mean both. Give one of the files a short name, like SUMMON "{near[0]}" '
                f'AS {near[0][:1].lower()}; and write {near[0][:1].lower()}.{node.name}')
        file = near[0] if near else next(iter(places), None)
        if file:
            self.reach(node, file)
        return places.get(file)

    def outside_as(self, node, alias, name):
        """What a.hit means after SUMMON "arena" AS a;"""
        if alias not in self.aliases[self.file]:
            # The whole name of something in the library, see with_aliases
            short = next((a for a, s in self.aliases[self.file].items() if s.name == alias), None)
            return self.error(node, f'{path_of(alias)} is called {short} here, so write {short}.{name}'
                if short else f'Write SUMMON "{alias}"; at the top to use {node.name}')
        file = self.aliases[self.file][alias].name
        self.used_files.add((self.file, file))
        found = self.places.get(name, {}).get(file)
        return found or self.error(node, f'There is no {name!r} in {path_of(file)}'
            + self.suggest(name, [name for name, places in self.places.items() if file in places]))

    def outside_names(self, kind):
        return [name for name, places in self.places.items()
            if any(isinstance(node, kind) for node in places.values())]

    def type_from(self, type_name):
        if type_name.name in PRIMITIVES:
            return PRIMITIVES[type_name.name]
        if isinstance(type_name, n.QuestShape):
            type = self.quest_type(type_name)
            return UNKNOWN if UNKNOWN in (*type.params, type.reward) else type
        if type_name.name in self.bound:
            return self.bound[type_name.name]
        if type_name not in self.types:
            found = self.outside(type_name)
            if isinstance(found, n.Chest):
                self.used_chests.add(found.info)
                found = found.info
            elif found is not UNKNOWN:
                found = self.unknown('CHEST', type_name, self.outside_names(n.Chest))
            self.types[type_name] = found
        return self.types[type_name]

    def quest_type(self, quest):
        """The type of a QUEST, or of a parameter that takes one."""
        return QuestType([self.param_type(p) for p in quest.params], self.reward_type(quest))

    def reward_type(self, quest):
        return array_of(self.type_from(quest.reward), quest.reward_dims) if quest.reward else NOTHING

    def var_type(self, var):
        return array_of(self.type_from(var.type_name), len(var.dims))

    def reach(self, node, file):
        """Only what a file SUMMONs itself can be used in it."""
        if file != self.file:
            self.used_files.add((self.file, file))
            if self.needs(file, self.file):
                self.error(node, f'{node.name!r} is in {path_of(file)}, which needs this file '
                    'itself. Move it here, or to a third file')
            elif file in self.summons[self.file] - self.opened[self.file]:
                alias = next(a for a, s in self.aliases[self.file].items() if s.name == file)
                self.error(node, f'{node.name!r} is in {path_of(file)}, so write {alias}.{node.name}')
            elif file not in self.summons[self.file]:
                self.error(node, f'{node.name!r} is in {path_of(file)}. {how_to_use(node.name, file)}')

    def unknown(self, kind, node, options):
        """There is no CHEST or QUEST with this name. Is it in another file?"""
        for file, source in self.project.items():
            if file not in self.summons and re.search(
                    rf'^[^?"]*\b{kind}\s+{node.name}\b', source, re.MULTILINE):
                return self.error(node, f'{node.name!r} is in {path_of(file)}. {how_to_use(node.name, file)}')
        return self.error(node, f'There is no {kind} named {node.name!r}'
            + self.suggest(node.name, options))

    def needs(self, file, other):
        return any(name == other or self.needs(name, other) for name in self.summons[file])

    def suggest(self, name, options):
        # Capitals matter in a name, but are easy to get wrong
        options = {option.lower(): option for option in options}
        close = get_close_matches(name.lower(), options, 1)
        return f'. Did you mean {options[close[0]]!r}?' if close else ''

    def check_new_name(self, node, kind='name'):
        if '.' in node.name:
            self.error(node, f"A new {kind} can't have a dot in it")
        elif node.name in self.aliases[self.file] and kind != 'field':
            file = self.aliases[self.file][node.name].name
            self.error(node, f'{node.name!r} already stands for {path_of(file)}')
        elif kind != 'field' and any(a.startswith(node.name + '.') for a in self.aliases[self.file]):
            self.error(node, f'{node.name!r} already stands for a folder that you SUMMON from')

    def add_symbol(self, node, type, constant=False):
        symbol = Symbol(node, type, self.file, constant, is_global=not self.scopes)
        if not self.copy:
            self.symbols.append(symbol)
        if self.scopes:
            self.check_new_name(node)
            *around, scope = self.scopes
            if node.name in scope:
                self.error(node, f'{node.name!r} is already declared in this block')
            scope[node.name] = symbol
            places = self.places.get(node.name, {})
            outside = [getattr(places.get(file), 'symbol', None)
                for file in (self.file, *sorted(self.opened[self.file]))]
            symbol.hides = next(filter(None, [s.get(node.name) for s in reversed(around)] + outside), None)
        return symbol

    def find(self, node):
        for scope in reversed(self.scopes):
            if node.name in scope:
                return scope[node.name]
        found = self.outside(node)
        if found is UNKNOWN:
            return UNKNOWN
        if isinstance(found, n.Var) and found.symbol:
            return found.symbol
        if self.quest_fits is node:
            if isinstance(found, n.Quest) and found.generics:
                return self.error(node, f'{node.name} works with any type, so it can only be called. '
                    'Put that call in a QUEST of your own and use that one')
            if isinstance(found, n.Quest):
                return found.info
            if found is BUILT_IN:
                return self.error(node, f'{node.name} is built into Mythos, so it can only be '
                    'called. Put that call in a QUEST of your own and use that one')
        if isinstance(found, n.Quest) or found is BUILT_IN or not found and node.name in QUESTS:
            return self.error(node, f'{node.name!r} is a QUEST. Call it with {node.name}(...)')
        if node.name in self.aliases[self.file]:
            file = self.aliases[self.file][node.name].name
            return self.error(node, f'{node.name!r} stands for the file {path_of(file)}. '
                f'Say what you want from it, like {node.name}.name')
        folder = [file for file in [*LIBRARY, *self.project] if file.startswith(node.name + '.')]
        if folder:
            return self.error(node, f'{node.name!r} is a folder. Say which file in it, like {folder[0]}')
        names = {*self.outside_names(n.Var), *(name for scope in self.scopes for name in scope)}
        return self.error(node, f'{node.name!r} is not declared'
            + self.suggest(node.name, names - {node.name}))

    # Declarations

    def declare(self, var):
        if var.type_name.name == 'QUEST':
            type = self.kept_quest(var)
        else:
            type, inner = self.var_type(var), self.bound.get(var.type_name.name)
            is_empty = var.init is None or any(var.dims)
            self.check_init(var, type)
            if is_empty and isinstance(inner, (ArrayType, QuestType)):
                self.error(var, f'{var.name} needs its values right away')
        if var.constant and var.init is None:
            self.error(var, f'PANDORA {var.name} needs a value, because it can never change')
        # Added last, so that GOLD a = a; doesn't see itself.
        var.symbol = self.add_symbol(var, type, var.constant)
        self.hand_over(var.init, var)

    def kept_quest(self, var, kind='variable'):
        """QUEST<GOLD> yow = x; always has a value, and takes the same as x."""
        shown = QuestType([], self.reward_type(var.type_name)).short
        if var.dims:
            return self.error(var, "An array can't hold a QUEST. A variable or a CHEST can")
        if var.init is None:
            return UNKNOWN if var.constant else self.error(var,
                f'Say which QUEST this is, like {shown} {var.name} = other;')
        if kind == 'field' and not isinstance(var.init, n.Name):
            return self.error(var.init, f'In a CHEST this has to be the name of a QUEST, like '
                f'{shown} {var.name} = other;')
        found = self.quest_or(var.init)
        if isinstance(found, QuestType) and found.short != shown:
            self.error(var, f'This gets a {found}, so write {found.short} {var.name}')
        if found is UNKNOWN or isinstance(found, QuestType):
            return found
        return self.error(var.init, f'{var.name} needs a QUEST but got {found}' + quest_tip(var.init))

    def check_init(self, var, type):
        for i, size in enumerate(var.dims):
            if size is not None:
                var.dims[i] = self.convert(size, GOLD, 'An array size')
        if isinstance(var.init, n.ArrayLit):
            self.check_literal(var.init, type, var.dims)
            if var.dims[0] is None:
                size = n.Num(var.line, var.char_line, str(len(var.init.items)))
                size.type = GOLD
                var.dims[0] = size
        elif var.init is not None:
            found = self.expr(var.init)
            if isinstance(found, ArrayType) and found != type and innermost(found) == innermost(type):
                self.error(var, f'This gets a {found} array, so write '
                    f"{var.type_name.name} {var.name}{'[]' * str(found).count('[]')}")
                return
            var.init = self.convert(var.init, type, var.name, checked=True)

    def check_literal(self, literal, type, dims):
        if type is UNKNOWN:
            type = ArrayType(UNKNOWN)
        if not isinstance(type, ArrayType):
            self.error(literal, 'This array is nested deeper than its declaration')
            return
        size = dims[0]
        if isinstance(size, n.Num) and size.text.isdigit() and len(literal.items) > int(size.text):
            self.error(literal, f'{len(literal.items)} values do not fit in an array of {size.text}')
        for i, item in enumerate(literal.items):
            if isinstance(item, n.ArrayLit):
                self.check_literal(item, type.item, dims[1:])
            else:
                literal.items[i] = self.convert(item, type.item, 'This array')

    # Statements

    def check_block(self, statements, scope=True):
        if scope:
            self.scopes.append({})
        for statement in statements:
            getattr(self, 'check_' + type(statement).__name__)(statement)
        if scope:
            self.scopes.pop()

    def check_Declare(self, node):
        for var in node.vars:
            self.declare(var)

    def check_ExprStatement(self, node):
        self.expr(node.value)

    def check_place(self, node, action):
        """Type of something that is about to be written to."""
        type = self.expr(node)
        if isinstance(node, n.Call):
            return self.error(node, f"Can't {action} the result of a QUEST")
        if type is UNKNOWN:
            return type
        if isinstance(node, n.Index) and node.base.type is SONG:
            return self.error(node, "The characters of a SONG can't be changed. Build a new SONG instead")
        root = node
        while isinstance(root, (n.Index, n.Field)):
            if isinstance(root, n.Field) and root.base.type.fields[root.name].constant:
                return self.error(node, f"{root.name!r} is a PANDORA and can't be changed")
            root = root.base
        if isinstance(root, n.Name) and root.symbol.constant:
            return self.error(node, f"{root.name!r} is a PANDORA and can't be changed")
        if isinstance(node, n.Name) and node.symbol.is_counted:
            return self.error(node, f"{node.name!r} is counted by its CHRONO, so it can't be "
                'changed here. Use a PROPHECY to count in another way')
        if node is not root:
            self.changed.setdefault(self.owner(node.base), node)
        return type

    def check_Assign(self, node):
        type = self.check_place(node.target, 'assign to')
        if isinstance(node.target, n.Name) and node.target.symbol:
            node.target.symbol.reads -= 1
            node.target.symbol.writes += 1
        if not node.op:
            node.value = self.convert(node.value, type, describe(node.target))
            self.hand_over(node.value, node.target)
            return
        value = self.expr(node.value)
        if UNKNOWN in (type, value):
            return
        result = self.binary_type(node, node.op, type, value)
        if result is SONG and type is SONG:
            node.value = self.to_song(node.value)
        elif result is not UNKNOWN:
            node.value = self.convert(node.value, type, describe(node.target), checked=True)

    def check_Offer(self, node):
        type = self.check_place(node.target, 'OFFER into')
        if type not in (UNKNOWN, *PRIMITIVES.values()):
            self.error(node.target, f"OFFER can't read a whole {type}. Read its parts one by one")

    def check_Echo(self, node):
        if node.value is None:
            return
        type = self.expr(node.value)
        if type in PRIMITIVES.values():
            node.value = self.to_song(node.value)
        elif type is not UNKNOWN:
            self.error(node.value, f"ECHO can't show {article(type)}. Show its parts one by one"
                if isinstance(type, (ArrayType, ChestType)) else f"ECHO can't show {type}")

    def check_Trial(self, node):
        branches = []
        for test, body in node.branches:
            test = self.condition(test, 'TRIAL')
            known = self.settled(test)
            if known:
                node.verdict = body
                break
            if known is None:
                branches.append((test, body))
            # Otherwise it is for another type, so it doesn't have to fit this one
        node.branches = branches
        for _, body in node.branches:
            self.check_block(body)
        self.check_block(node.verdict or [])

    def check_Hydra(self, node):
        subject = self.expr(node.subject)
        if subject not in (UNKNOWN, *PRIMITIVES.values()):
            self.error(node.subject, f"HYDRA can't compare {article(subject)}")
            subject = UNKNOWN
        shown = type_shown(node.subject)
        if self.copy and shown and all(isinstance(head.value, n.Text) for head in node.heads):
            # The type decides which HEAD it is, so the others don't have to fit
            fits = [index for index, head in enumerate(node.heads) if head.value.value == shown]
            shared = next((head.body for head in node.heads[fits[0]:] if head.body), None) if fits else None
            node.heads, node.slain = [], shared or node.slain
        self.inside.append('hydra')
        for i, head in enumerate(node.heads):
            head.value = self.convert(head.value, subject, 'This HEAD')
            self.check_block(head.body)
            # Without statements, a HEAD shares the ones of the next block
            is_last = i == len(node.heads) - 1 and node.slain is None
            if (head.body or is_last) and not leaves(head.body):
                self.error(head, 'This HEAD needs CHOP; at its end')
        self.check_block(node.slain or [])
        self.inside.pop()

    def check_loop_target(self, target):
        if isinstance(target, n.Var):
            target.symbol = self.add_symbol(target, self.type_from(target.type_name))
            target.symbol.is_loop = True
            return target.symbol.type
        return self.check_place(target, 'loop with')

    def check_loop_body(self, body):
        self.inside.append('loop')
        self.check_block(body)
        self.inside.pop()

    def check_Chrono(self, node):
        # The bounds can't use the new name, so check them before adding it.
        bounds = [node.past, node.future] + ([node.day] if node.day else [])
        for bound in bounds:
            self.expr(bound)
        self.scopes.append({})
        type = self.check_loop_target(node.target)
        if isinstance(node.target, n.Var):
            node.target.symbol.is_counted = True
        if type not in (UNKNOWN, *NUMBERS):
            type = self.error(node.target, f'CHRONO counts with GOLD or SILVER, not {type}')
        node.past = self.convert(node.past, type, 'PAST', checked=True)
        node.future = self.convert(node.future, type, 'FUTURE', checked=True)
        if node.day:
            node.day = self.convert(node.day, type, 'DAY', checked=True)
            if constant_number(node.day) == 0:
                self.error(node.day, 'DAY 0 would never move, so the CHRONO would never end')
        self.check_loop_body(node.body)
        self.scopes.pop()

    def check_Hermes(self, node):
        source = self.expr(node.source)
        item = UNKNOWN
        if source is SONG:
            item = SONG
        elif isinstance(source, ArrayType):
            item = source.item
        elif source is not UNKNOWN:
            self.error(node.source, f'HERMES needs an array or a SONG, not {article(source)}')
        self.scopes.append({})
        type = self.check_loop_target(node.target)
        if UNKNOWN not in (type, item) and type != item and (item, type) != (GOLD, SILVER):
            self.error(node.target, f'HERMES gives {item} values here, which do not fit in {type}')
        self.hand_over(node.source, node.target)
        self.check_loop_body(node.body)
        self.scopes.pop()

    def check_Prophecy(self, node):
        node.condition = self.condition(node.condition, 'PROPHECY')
        self.check_loop_body(node.body)

    def check_Jump(self, node):
        block, name = ('hydra', 'a HYDRA') if node.word == 'CHOP' else (
            'loop', 'a CHRONO, HERMES or PROPHECY')
        if block not in self.inside:
            self.error(node, f'{node.word} can only be used inside {name}')

    def check_Bestow(self, node):
        if self.quest is None:
            self.error(node, 'BESTOW can only be used inside a QUEST')
        elif self.quest.reward is NOTHING:
            # BESTOW NONE; is the older way to write BESTOW;
            if node.value and not isinstance(node.value, n.Nothing):
                self.expr(node.value)
                self.error(node, f'{self.quest.name} has no REWARD, so it can only BESTOW;')
            node.value = None
        elif node.value is None:
            self.error(node, f'{self.quest.name} must BESTOW a value of type {self.quest.reward}')
        else:
            reward = self.quest.reward
            found = self.quest_or(node.value) if isinstance(reward, QuestType) else self.expr(node.value)
            if isinstance(found, ArrayType) and found != reward and innermost(found) == innermost(reward):
                brackets = '[]' * str(found).count('[]')
                self.error(node.value, f'This gives back a {found} array, so write '
                    f'REWARD {self.quest.node.reward.name}{brackets}')
                return
            node.value = self.convert(node.value, reward, f'The REWARD of {self.quest.name}', checked=True)
            self.hand_over(node.value, None)

    # Expressions

    def expr(self, node):
        node.type = getattr(self, 'expr_' + type(node).__name__)(node)
        return node.type

    def quest_or(self, node):
        """Same as expr, for a place where the name of a QUEST is fine too. It
        then stands for the QUEST itself, instead of for calling it."""
        self.quest_fits = node
        return self.expr(node)

    def convert(self, node, wanted, what, checked=False):
        """Check that a value fits where it is going, converting it if needed."""
        if not checked:
            # With a mistake in the place it goes to, a QUEST could still be right
            self.quest_or(node) if isinstance(wanted, QuestType) or wanted is UNKNOWN else self.expr(node)
        found = node.type
        if UNKNOWN in (found, wanted) or found == wanted:
            return node
        if found is GOLD and wanted is SILVER:
            return self.converted(node, SILVER)
        if found is NONE and isinstance(wanted, ChestType):
            node.type = wanted
            return node
        if isinstance(wanted, QuestType) and isinstance(node, n.Call):
            self.error(node, f'{what} needs {wanted} but got {found}' + quest_tip(node))
        elif found is NOTHING:
            self.error(node, f'{node.name} has no REWARD, so it has no value to use')
        elif found is NONE:
            self.error(node, f'Only a CHEST can be NONE, but {what.replace("The ", "the ")} is {wanted}')
        else:
            tip = {(SILVER, GOLD): '. Use GOLD(...) to drop the decimals',
                (SONG, GOLD): '. Use GOLD(...) to convert it',
                (SONG, SILVER): '. Use SILVER(...) to convert it',
                (GOLD, SONG): '. Use SONG(...) to convert it',
                (SILVER, SONG): '. Use SONG(...) to convert it',
                (FATE, SONG): '. Use SONG(...) to convert it'}.get((found, wanted), '')
            if isinstance(found, QuestType) and isinstance(node, n.Name) and found.reward == wanted:
                tip = f'. Call it with {node.name}(...)'
            self.error(node, f'{what} needs {wanted} but got {found}{tip}')
        return node

    def converted(self, node, type):
        out = n.Convert(node.line, node.char_line, node)
        out.type = type
        return out

    def to_song(self, node):
        return node if node.type is SONG else self.converted(node, SONG)

    def condition(self, node, what):
        type = self.expr(node)
        if type not in (FATE, UNKNOWN):
            self.error(node, f'{what} needs a FATE (BLESSED or CURSED) but got {type}')
        return node

    def expr_Num(self, node):
        if '.' in node.text:
            if float(node.text) == float('inf'):
                return self.error(node, 'This number is too big for SILVER')
            return SILVER
        if int(node.text) > MAX_GOLD:
            return self.error(node, f'{node.text} is too big for GOLD. The biggest is {MAX_GOLD}')
        return GOLD

    def expr_Text(self, node):
        return SONG

    def expr_Bool(self, node):
        return FATE

    def expr_Nothing(self, node):
        return NONE

    def expr_Name(self, node):
        symbol = self.find(node)
        if symbol is UNKNOWN:
            return UNKNOWN
        if isinstance(symbol, QuestInfo):
            node.quest = symbol
            symbol.is_called |= not self.quest or symbol is not self.quest.origin
            self.kept.append(symbol)
            return symbol.type
        node.symbol = symbol
        symbol.reads += 1
        return symbol.type

    def expr_Index(self, node):
        base = self.expr(node.base)
        node.index = self.convert(node.index, GOLD, 'An index')
        if base is SONG:
            return SONG
        if isinstance(base, ArrayType):
            return base.item
        if base is not UNKNOWN:
            self.error(node, f"[ ] needs an array or a SONG, not {article(base)}")
        return UNKNOWN

    def expr_Field(self, node):
        base = self.expr(node.base)
        if base is UNKNOWN:
            return UNKNOWN
        if not isinstance(base, ChestType):
            return self.error(node, f"{article(base)} has no fields, so .{node.name} doesn't work here")
        if node.name not in base.fields:
            return self.error(node, f'{base} has no field named {node.name!r}'
                + self.suggest(node.name, base.fields))
        return base.fields[node.name].type

    def expr_Call(self, node):
        found = None
        if node.name == 'ORACLE':
            return self.oracle(node)
        if node.name not in PRIMITIVES and node.name != 'GEMINI':
            found = self.called(node)
        is_quest = isinstance(found, (QuestInfo, QuestType))
        fits = [isinstance(wanted, QuestType) or wanted is UNKNOWN for wanted in found.params] if is_quest else []
        args = [self.quest_or(arg) if fit else self.expr(arg)
            for arg, fit in zip_longest(node.args, fits[:len(node.args)])]
        if node.name in PRIMITIVES:
            return self.conversion(node, PRIMITIVES[node.name], *args)
        if node.name == 'GEMINI':
            return self.twin(node, *args)
        if found is BUILT_IN:
            return self.native(node, args)
        if not is_quest:
            return UNKNOWN
        name = describe(node.callee or node)
        if len(args) != len(found.params):
            self.error(node, f'{name} takes {count(len(found.params))} but got {len(args)}')
        if node.target and node.target.generics:
            node.target = self.copy_for(node, found, args) if len(args) == len(found.params) else None
            if not node.target:
                return found.reward
            found = node.target
        params = node.target.node.params if node.target else []
        for i, (arg, wanted) in enumerate(zip(node.args, found.params)):
            what = f'{params[i].name!r} of {name}' if params else f'Value {i + 1} of {name}'
            arg = node.args[i] = self.convert(arg, wanted, what, checked=True)
            if params:
                self.hand_over(arg, params[i])
            else:
                self.given.append((i, arg, found, self.file))
        return found.reward

    def called(self, node):
        """What a call runs: the QuestInfo of the QUEST with that name, the
        QuestType of a variable or field that holds one, or BUILT_IN."""
        if node.callee:
            type = self.expr(node.callee)
            return type if type is UNKNOWN or isinstance(type, QuestType) else self.error(
                node, f'{describe(node.callee)!r} is not a QUEST')
        symbol = next((s[node.name] for s in reversed(self.scopes) if node.name in s), None)
        found = None if symbol else self.outside(node)
        if isinstance(found, n.Quest):
            node.target = found.info
            node.target.is_called |= not self.quest or node.target is not self.quest.origin
            return node.target
        if found is BUILT_IN:
            node.name = node.name.rpartition('.')[2]
        if found is UNKNOWN or found is BUILT_IN:
            return found
        if isinstance(found, n.Var):
            symbol = found.symbol
            if not symbol and found.type_name.name == 'QUEST':
                return self.error(node, f'{node.name!r} is not declared yet, that is on line {found.line}')
        if symbol and symbol.type is UNKNOWN:
            symbol.reads += 1
            return UNKNOWN
        if symbol and isinstance(symbol.type, QuestType):
            node.callee = n.Name(node.line, node.char_line, node.name)
            node.callee.symbol, node.callee.type = symbol, symbol.type
            symbol.reads += 1
            return symbol.type
        if symbol or found:
            return self.error(node, f'{node.name!r} is not a QUEST')
        if node.name in QUESTS:
            file = QUESTS[node.name]
            return self.error(node, f'{node.name} is in {path_of(file)}. {how_to_use(node.name, file)}')
        if node.name in FOLDER_QUESTS and node.name not in self.places:
            file = FOLDER_QUESTS[node.name]
            return self.error(node, f'{node.name} is in {path_of(file)}. {how_to_use(node.name, file)}')
        return self.unknown('QUEST', node, [*self.outside_names(n.Quest), *QUESTS])

    def conversion(self, node, wanted, found):
        if found is not UNKNOWN and found not in CONVERSIONS[wanted]:
            names = [str(type) for type in CONVERSIONS[wanted]]
            self.error(node.args[0], f"{wanted}(...) converts {', '.join(names[:-1])} or "
                f'{names[-1]}, not {article(found)}')
        return wanted

    def oracle(self, node):
        """The name of a type, which is known before the program runs."""
        value, = node.args
        if self.quest_or(value) is NOTHING:
            self.error(value, f'{value.name} has no REWARD, so there is no value with a type')
        return SONG

    def twin(self, node, found):
        if found is UNKNOWN or isinstance(found, (ArrayType, ChestType)):
            return found
        tip = f'. {found} is always copied, so leave GEMINI out' if found in PRIMITIVES.values() else ''
        return self.error(node.args[0], f'GEMINI copies a CHEST or an array, not {article(found)}{tip}')

    def native(self, node, args):
        """A QUEST of basics.myth that is built into the compiler."""
        size, takes = NATIVE[node.name]
        measures = node.name == 'MEASURE'
        if len(args) != size:
            self.error(node, f'{node.name} takes {count(size)} but got {len(args)}')
            return GOLD if measures else UNKNOWN
        for arg, found in zip(node.args, args):
            fits = found is SONG or isinstance(found, ArrayType) if measures else found in NUMBERS
            if not fits and found is not UNKNOWN:
                self.error(arg, f'{node.name} takes {takes}, not {article(found)}')
                args = [UNKNOWN]
        if measures:
            return GOLD
        if UNKNOWN in args:
            return UNKNOWN
        result = SILVER if SILVER in args else GOLD
        node.args = [self.convert(arg, result, '', checked=True) for arg in node.args]
        return result

    def expr_Unary(self, node):
        type = self.expr(node.operand)
        if type is UNKNOWN:
            return FATE if node.op == 'NOT' else UNKNOWN
        if node.op == 'NOT':
            if type is not FATE:
                self.error(node, f'NOT needs a FATE but got {type}')
            return FATE
        if type not in NUMBERS:
            return self.error(node, f'- needs GOLD or SILVER but got {type}')
        return type

    def expr_Binary(self, node):
        left, right = self.expr(node.left), self.expr(node.right)
        if UNKNOWN in (left, right):
            return UNKNOWN if node.op in '+-*/%^' else FATE
        result = self.binary_type(node, node.op, left, right)
        if node.op == '+' and result is SONG:
            node.left, node.right = self.to_song(node.left), self.to_song(node.right)
        elif left in NUMBERS and right in NUMBERS and left is not right:
            node.left = self.convert(node.left, SILVER, '', checked=True)
            node.right = self.convert(node.right, SILVER, '', checked=True)
        return result

    def binary_type(self, node, op, left, right):
        both_numbers = left in NUMBERS and right in NUMBERS
        if op in '+-*/%^':
            if both_numbers:
                return GOLD if left is right is GOLD else SILVER
            simple = PRIMITIVES.values()
            if op == '+' and SONG in (left, right) and left in simple and right in simple:
                return SONG
            return self.error(node, f"{op} doesn't work between {left} and {right}")
        if op in ('AND', 'OR'):
            fits = left is right is FATE
        elif op in ('==', '!='):
            fits = both_numbers or left in (SONG, FATE) and left is right or (
                isinstance(left, ChestType) and right in (left, NONE)
                or isinstance(right, ChestType) and left is NONE)
        else:
            fits = both_numbers or left is right is SONG
        if not fits:
            self.error(node, f"{op} doesn't work between {left} and {right}")
        return FATE


def quest_tip(node):
    """yow = x(); runs x, while yow = x; is about the QUEST itself."""
    return '. Leave the ( ) out to use the QUEST itself' if isinstance(node, n.Call) else ''


def how_to_use(name, file):
    """The SUMMON for something in another file."""
    then = f'and write {file}.{name}' if '.' in file else 'to use it'
    return f'Write SUMMON "{file}"; at the top {then}'


def type_shown(node):
    """The type that ORACLE(x) gives, or the text itself: "GOLD" """
    if isinstance(node, n.Text):
        return node.value
    if isinstance(node, n.Call) and node.name == 'ORACLE' and isinstance(node.args[0], n.Name):
        return str(node.args[0].type)
    return None


def article(type):
    if isinstance(type, ArrayType):
        return f'an array ({type})'
    return f'a {type}' if isinstance(type, ChestType) else str(type)


def count(number):
    return f'{number} value' + ('' if number == 1 else 's')


def describe(node):
    """The source text of a place, for messages: p.items[...]"""
    if isinstance(node, n.Field):
        return f'{describe(node.base)}.{node.name}'
    if isinstance(node, n.Index):
        return f'{describe(node.base)}[...]'
    return getattr(node, 'name', 'This')


def constant_number(node):
    if isinstance(node, n.Convert):
        return constant_number(node.value)
    if isinstance(node, n.Unary) and node.op == '-':
        value = constant_number(node.operand)
        return None if value is None else -value
    return float(node.text) if isinstance(node, n.Num) else None


def always_bestows(statements):
    """True when these statements can never run to their end."""
    return any(never_ends(s) for s in statements)


def never_ends(node):
    if isinstance(node, n.Bestow):
        return True
    if isinstance(node, n.Trial):
        return node.verdict is not None and always_bestows(node.verdict) and all(
            always_bestows(body) for _, body in node.branches)
    if isinstance(node, n.Hydra):
        # Every HEAD leaves by itself or shares the next block, so SLAIN has
        # to BESTOW, and no HEAD may go to the end of the HYDRA with a CHOP.
        return node.slain is not None and always_bestows(node.slain) and not any(
            has_jump(head.body, 'CHOP') for head in node.heads) and not has_jump(node.slain, 'CHOP')
    if isinstance(node, n.Prophecy):
        forever = isinstance(node.condition, n.Bool) and node.condition.value
        return forever and not has_jump(node.body, 'STOP')
    return False


def leaves(block):
    """True when a block always ends in CHOP, STOP, SKIP or BESTOW."""
    return any(
        isinstance(s, n.Jump) or never_ends(s) or (
            isinstance(s, n.Trial) and s.verdict is not None
            and all(leaves(inner) for inner in s.blocks()))
        for s in block)


def has_jump(statements, word):
    """True when a STOP or CHOP in here belongs to the block around it."""
    loops, own = (n.Chrono, n.Hermes, n.Prophecy), n.Hydra
    for s in statements:
        if isinstance(s, n.Jump) and s.word == word:
            return True
        if isinstance(s, loops if word == 'STOP' else own):
            continue
        blocks = s.blocks() + [head.body for head in getattr(s, 'heads', [])]
        if any(has_jump(block, word) for block in blocks):
            return True
        if never_ends(s):
            return False  # nothing after this can run
    return False
