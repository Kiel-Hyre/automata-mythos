"""
Code generator: turns a checked syntax tree into a WebAssembly module.

WebAssembly is a stack machine: an instruction takes its inputs off the stack
and leaves its answer there. So ``a + b`` becomes: push a, push b, add.
"""
import re
from contextlib import contextmanager

from . import nodes as n
from .check import constant_number
from .library import LIBRARY
from .datatypes import (
    FATE, GOLD, NONE, NOTHING, PRIMITIVES, SILVER, SONG, ArrayType, ChestType, QuestType,
    depth, innermost
)
from .runtime import (
    COLLECT_EVERY, DATA_START, FAILURES, MEMORY_SIZE, ROOTS_SIZE, SCRATCH_END, load_runtime
)
from .wasm import Function, Module

ARITHMETIC = {'+': 'add', '-': 'sub', '*': 'mul', '/': 'div', '%': 'mod', '^': 'pow'}
# These hand out memory, and so do the makers of CHESTs and arrays
ALLOCATING = {'$offer', '$song_join', '$song_at', '$song_character', '$gold_to_song',
    '$silver_to_song', '$new_array', '$new_block', '$twin'}
COMPARE = {'==': 'eq', '!=': 'ne', '<': 'lt', '>': 'gt', '<=': 'le', '>=': 'ge'}


class CodeGenerator:

    def __init__(self, program, files, memory=MEMORY_SIZE):
        self.program = program
        self.files = files  # names, the main one first
        self.file = files[0]  # the one that code is being made for
        self.memory = memory
        self.module = Module(memory)
        self.function = None
        self.names = {}  # Symbol or QuestInfo -> its WebAssembly name
        self.taken = {}  # how often a name was asked for, see unique
        self.songs = {}  # text -> address
        self.data_end = DATA_START
        self.makers = {}  # type -> the function that creates one
        self.label_count = 0
        self.exits = []  # (word, label) that STOP, SKIP and CHOP go to
        self.uses_library = any(quest.file in LIBRARY for quest in program.quests)

    def generate(self):
        module = self.module
        module.imports, self.runtime = load_runtime(self.memory)

        for var in self.program.globals:
            name = self.names[var.symbol] = self.unique(f'$global_{var.name}')
            wasm = var.symbol.type.wasm
            module.globals.append((name, wasm, 0.0 if wasm == 'f64' else 0))

        for quest in self.program.quests:
            types = '_'.join(map(str, quest.info.bound.values()))
            name = quest.name + (f'<{types}>' if types else '')
            self.names[quest.info] = self.unique('$quest_' + re.sub(r'[^\w<>.]+', '_', name))
        quests = [self.quest(quest) for quest in self.program.quests]
        with self.building(Function('$main')) as main:
            for var in self.program.globals:
                self.file = var.file
                self.initialise(var)
            self.file = self.files[0]
            self.block(self.program.body)

        own = list(self.makers.values()) + quests + [main]
        has_frames = self.add_frames(own)
        roots = -(-self.data_end // 8) * 8
        module.start = roots + (ROOTS_SIZE if has_frames else 0)
        module.functions = self.runtime + [self.mark_globals()] + own
        module.globals += [
            ('$roots_start', 'i32', roots),
            ('$roots', 'i32', roots),
            ('$heap_start', 'i32', module.start),
            ('$heap', 'i32', module.start),
            ('$free', 'i32', 0),
            ('$limit', 'i32', 0),
            ('$budget', 'i32', COLLECT_EVERY),
            ('$queue', 'i32', 0),
            ('$last_twin', 'i32', 0),
            ('$cursor', 'i32', SCRATCH_END),
            ('$stopped', 'i32', 0),
            ('$scale', 'f64', 1.0),
            ('$call_line', 'i32', 0),
            ('$call_col', 'i32', 0)]
        module.exports = [('main', '$main'), ('alloc', '$alloc')]
        if any(quest.body is None and quest.info.reward.is_address and quest.info.reward is not SONG
                for quest in self.program.quests):
            module.exports += [('array', '$new_array'), ('hasAddresses', '$has_addresses')]
        module.leave_out_unused()
        return module

    # Working with the collector, see $collect in runtime.py

    def root(self, name):
        """Tell the collector about the address in a local, from here on."""
        slots = self.function.slots
        self.emit('root', slots.setdefault(name, len(slots)), name)

    def keep(self, *later):
        """The address on the stack is still needed after these parts have run.
        If they run a QUEST the collector has to know, because it can't see the
        stack."""
        if any(calls_quest(part) for part in later):
            temporary = self.take_temporary('i32')
            self.function.held.append(temporary)  # until the statement is done
            self.emit('local.tee', temporary[0])
            self.root(temporary[0])

    def add_safe_point(self, start):
        """Let the collector run at ``start`` if the code after it uses memory.
        Nothing may be on the stack there."""
        body = self.function.body
        if any(op == 'call' and (args[0] in ALLOCATING or args[0].startswith(('$chest_', '$array_', '$host_', '$std.')))
                for op, *args in body[start:]):
            body.insert(start, ('safe point',))

    def add_frames(self, functions):
        """Write out ``root`` and ``safe point``, which aren't real instructions.

        Only a function that can be busy while the collector runs has to tell
        what it uses. Returns whether there are any.
        """
        collecting = {f.name for f in functions if ('safe point',) in f.body}
        size = None
        while size != len(collecting):
            size = len(collecting)
            collecting |= {f.name for f in functions
                if any(i[0] == 'call' and i[1] in collecting or
                    i[0] == 'call_indirect' and not collecting.isdisjoint(self.module.table)
                    for i in f.body)}
        has_frames = False
        for function in functions:
            framed = bool(function.slots) and function.name in collecting
            has_frames |= framed
            leave = [('local.get', '$frame'), ('global.set', '$roots')] if framed else []
            body = []
            if framed:
                function.locals.append(('$frame', 'i32'))
                body += [('i32.const', 4 * len(function.slots)), ('call', '$enter'),
                    ('local.set', '$frame')]
                for slot in range(len(function.slots)):
                    body += [('local.get', '$frame'), ('i32.const', 0), ('i32.store', 4 * slot)]
            for op, *args in function.body:
                if op == 'root':
                    if framed:
                        slot, name = args
                        body += [('local.get', '$frame'), ('local.get', name), ('i32.store', 4 * slot)]
                elif op == 'safe point':
                    body += [('global.get', '$budget'), ('i32.const', 0), ('i32.lt_s',),
                        ('if', self.label('collect')), ('call', '$collect'), ('end',)]
                else:
                    if op == 'return':
                        body += leave
                    body.append((op, *args))
            function.body = body if body and body[-1] == ('unreachable',) else body + leave
        return has_frames

    def mark_globals(self):
        with self.building(Function('$mark_globals')) as function:
            for var in self.program.globals:
                if var.symbol.type.is_address:
                    self.emit('global.get', self.names[var.symbol])
                    self.emit('call', '$mark')
        return function

    # Helpers

    def emit(self, *instruction):
        self.function.body.append(instruction)

    def unique(self, name):
        """Two files can both have a QUEST hit. The second is $quest_hit.2"""
        self.taken[name] = self.taken.get(name, 0) + 1
        return name if self.taken[name] == 1 else f'{name}.{self.taken[name]}'

    def label(self, name):
        self.label_count += 1
        return f'${name}_{self.label_count}'

    @contextmanager
    def building(self, function, file=None):
        """Send ``emit`` to another function for a while."""
        outer = self.function, self.exits, self.file
        self.function, self.exits, self.file = function, [], file or self.file
        function.free = []  # temporary locals that can be used again
        function.held = []  # and those that can't yet, see keep
        function.slots = {}  # local -> its place in the frame
        yield function
        self.function, self.exits, self.file = outer

    def local(self, name, wasm):
        name = f'${name}_{len(self.function.params) + len(self.function.locals)}'
        self.function.locals.append((name, wasm))
        return name

    def take_temporary(self, wasm):
        free = self.function.free
        found = next((t for t in free if t[1] == wasm), None)
        if found:
            free.remove(found)
        return found or (self.local('temp', wasm), wasm)

    @contextmanager
    def temporary(self, wasm):
        found = self.take_temporary(wasm)
        yield found[0]
        self.function.free.append(found)

    def position(self, node):
        if self.file in LIBRARY:
            self.emit('global.get', '$call_line')
            self.emit('global.get', '$call_col')
            return
        # The file goes in the upper bits, see mythos.mjs
        self.emit('i32.const', self.files.index(self.file) << 20 | node.line)
        self.emit('i32.const', node.char_line)

    def song(self, text):
        """Address of a piece of text stored inside the module."""
        if not text:
            return 0
        if text not in self.songs:
            data = text.encode()
            address = self.songs[text] = -(-self.data_end // 4) * 4
            self.module.data.append((address, len(data).to_bytes(4, 'little') + data))
            self.data_end = address + 4 + len(data)
        return self.songs[text]

    # QUESTs and values that are built when declared

    def quest(self, quest):
        params = []
        for i, param in enumerate(quest.params):
            self.names[param.symbol] = f'${param.name}_{i}'
            params.append((f'${param.name}_{i}', param.symbol.type.wasm))
        reward = quest.info.reward
        function = Function(self.names[quest.info], params, reward.wasm)
        with self.building(function, quest.file):
            for param, (name, _) in zip(quest.params, params):
                if param.symbol.type.is_address:
                    self.root(name)
            start = len(function.body)
            if quest.body is None:
                for name, _ in params:
                    self.emit('local.get', name)
                self.position(quest)
                self.emit('call', self.hosted(quest, params, reward))
            else:
                self.block(quest.body)
            self.add_safe_point(start)
            if reward is not NOTHING and quest.body is not None:
                self.emit('unreachable')  # the checker made sure of this
        return function

    def hosted(self, quest, params, reward):
        """What does the work for a QUEST without a block. When runtime.py doesn't
        have it, the computer has to do it, by a name that also tells how to
        read its values: read(SONG) SONG"""
        own = f'${quest.file}.{quest.name}'
        if any(function.name == own for function in self.runtime):
            return own
        host = Function(f'$host_{quest.file}.{quest.name}',
            params + [('$line', 'i32'), ('$col', 'i32')], reward.wasm)
        types = ', '.join(map(str, quest.info.params))
        name = f'{quest.name}({types})' + ('' if reward is NOTHING else f' {reward}')
        self.module.imports.append((quest.file, name, host))
        return host.name

    def remember_call(self, node, target=None):
        """For a mistake while something in the library runs, like reading a file
        that isn't there. The line in your own file is what helps then."""
        if self.uses_library and self.file not in LIBRARY and (not target or target.node.file in LIBRARY):
            self.position(node)
            self.emit('global.set', '$call_col')
            self.emit('global.set', '$call_line')
            return True
        return False

    def forget_call(self):
        """The library is done, so later mistakes are on lines of their own."""
        for name in ('$call_line', '$call_col'):
            self.emit('i32.const', 0)
            self.emit('global.set', name)

    def default(self, type):
        """Push the value a declaration has when it isn't given one."""
        if isinstance(type, ChestType):
            self.emit('call', self.chest_maker(type))
        else:
            self.emit(type.wasm + '.const', 0.0 if type is SILVER else 0)

    def chest_maker(self, type):
        if type not in self.makers:
            name = self.unique(f'$chest_{type.chest.name}')
            function = self.makers[type] = Function(name, result='i32')
            with self.building(function, type.chest.file):
                chest = self.local('chest', 'i32')
                self.emit('i32.const', type.byte_size)
                self.emit('call', '$new_block')
                self.emit('local.set', chest)
                if type.address_count:
                    self.emit('local.get', chest)
                    self.emit('i32.const', type.address_count)
                    self.emit('i32.store')
                    self.emit('local.get', chest)
                    self.emit('call', '$has_addresses')
                self.root(chest)
                for field in type.fields.values():
                    self.emit('local.get', chest)
                    self.first_value(field.var, field.type)
                    self.emit(field.type.wasm + '.store', field.offset)
                self.emit('local.get', chest)
        return self.makers[type].name

    def array_maker(self, type):
        """A function that takes every size and returns a filled array."""
        if type not in self.makers:
            deep, base = depth(type), innermost(type)
            sizes = [(f'$size_{i}', 'i64') for i in range(deep)]
            item = base.chest.name if isinstance(base, ChestType) else str(base).split('<')[0].split('(')[0]
            function = self.makers[type] = Function(self.unique(f'$array_{item}_{deep}'),
                sizes + [('$line', 'i32'), ('$col', 'i32')], 'i32')
            with self.building(function):
                array = self.local('array', 'i32')
                self.emit('local.get', '$size_0')
                self.emit('i32.const', type.item.size)
                self.emit('local.get', '$line')
                self.emit('local.get', '$col')
                self.emit('call', '$new_array')
                self.emit('local.set', array)
                if type.item.is_address:
                    self.emit('local.get', array)
                    self.emit('call', '$has_addresses')
                self.root(array)
                if deep > 1 or isinstance(base, ChestType):
                    with self.each_item(array, type.item):
                        if deep > 1:
                            for name, _ in function.params[1:]:
                                self.emit('local.get', name)
                            self.emit('call', self.array_maker(type.item))
                        else:
                            self.default(base)
                        self.emit(type.item.wasm + '.store', 8)
                self.emit('local.get', array)
        return self.makers[type].name

    @contextmanager
    def each_item(self, array, item_type):
        """Loop over an array. The body starts with the item's address pushed,
        8 bytes too low, so it has to use offset 8."""
        done, again = self.label('done'), self.label('again')
        with self.temporary('i32') as i:
            self.emit('i32.const', 0)
            self.emit('local.set', i)
            self.emit('block', done)
            self.emit('loop', again)
            self.emit('local.get', i)
            self.emit('local.get', array)
            self.emit('i32.load')
            self.emit('i32.ge_u')
            self.emit('br_if', done)
            self.emit('local.get', array)
            self.emit('local.get', i)
            self.emit('i32.const', item_type.size)
            self.emit('i32.mul')
            self.emit('i32.add')
            yield
            self.emit('local.get', i)
            self.emit('i32.const', 1)
            self.emit('i32.add')
            self.emit('local.set', i)
            self.emit('br', again)
            self.emit('end')
            self.emit('end')

    def first_value(self, var, type):
        if var.init and not isinstance(var.init, n.ArrayLit):
            self.expr(var.init)
            return
        if not var.dims:
            self.default(type)
            return
        for size in var.dims:
            self.expr(size)
        for _ in range(depth(type) - len(var.dims)):
            self.emit('i64.const', 0)  # T list[] = {a, b}; where T is an array itself
        self.position(var)
        self.emit('call', self.array_maker(type))
        if var.init:
            self.fill(var.init, type)

    def fill(self, literal, type):
        """Store a literal's values in the array on the stack, and leave it there."""
        with self.temporary('i32') as array:
            self.emit('local.set', array)
            if calls_quest(literal):
                self.root(array)
            for i, item in enumerate(literal.items):
                self.emit('local.get', array)
                self.emit('i64.const', i)
                self.emit('i32.const', type.item.size)
                self.position(item)
                self.emit('call', '$item_at')
                if isinstance(item, n.ArrayLit):
                    # this one already exists, so fill it instead of replacing it
                    self.emit('i32.load')
                    self.fill(item, type.item)
                    self.emit('drop')
                else:
                    self.expr(item)
                    self.emit(type.item.wasm + '.store')
            self.emit('local.get', array)

    def initialise(self, var):
        symbol = var.symbol
        self.first_value(var, symbol.type)
        if not symbol.is_global:
            self.names[symbol] = self.local(var.name, symbol.type.wasm)
        self.set(symbol)

    def set(self, symbol):
        name = self.names[symbol]
        self.emit('global.set' if symbol.is_global else 'local.set', name)
        if symbol.type.is_address and not symbol.is_global:
            self.root(name)

    # Statements

    def block(self, statements):
        function = self.function
        for statement in statements:
            count = len(function.held)
            getattr(self, 'emit_' + type(statement).__name__)(statement)
            function.free += function.held[count:]
            del function.held[count:]

    def emit_Declare(self, node):
        for var in node.vars:
            self.initialise(var)

    def emit_ExprStatement(self, node):
        self.expr(node.value)
        if node.value.type is not NOTHING:
            self.emit('drop')

    @contextmanager
    def store(self, target, *later):
        """Store what the body pushes into a variable, field or array item.
        ``later`` is what runs before it is stored."""
        if isinstance(target, n.Name):
            yield
            self.set(target.symbol)
        else:
            offset = self.address(target, *later)
            yield
            self.emit(target.type.wasm + '.store', offset)

    def emit_Assign(self, node):
        target, type = node.target, node.target.type
        if not node.op:
            with self.store(target, node.value):
                self.expr(node.value)
        elif isinstance(target, n.Name):
            self.operand(target, node.value)
            self.expr(node.value)
            self.operate(node, node.op, type)
            self.set(target.symbol)
        else:
            # Work the address out only once: a[next()] += 1; calls next() once.
            offset = self.address(target, node.value)
            with self.temporary('i32') as address:
                self.emit('local.tee', address)
                self.emit('local.get', address)
                self.emit(type.wasm + '.load', offset)
                if type.is_address:
                    self.keep(node.value)
                self.expr(node.value)
                self.operate(node, node.op, type)
                self.emit(type.wasm + '.store', offset)

    def emit_Offer(self, node):
        type = node.target.type
        with self.store(node.target):
            self.emit('call', '$offer')
            if type is not SONG:
                self.convert(node, SONG, type)

    def emit_Echo(self, node):
        if node.value is None:
            self.emit('i32.const', 0)
        else:
            self.expr(node.value)
        self.emit('call', '$echo')

    def emit_Trial(self, node):
        labels = []
        for test, body in node.branches:
            labels.append(self.label('trial'))
            self.expr(test)
            self.emit('if', labels[-1])
            self.block(body)
            self.emit('else')
        self.block(node.verdict or [])
        for _ in labels:
            self.emit('end')

    def emit_Hydra(self, node):
        end, slain = self.label('hydra_end'), self.label('slain')
        heads = [self.label('head') for _ in node.heads]
        type = node.subject.type
        subject = self.local('subject', type.wasm)
        self.expr(node.subject)
        self.emit('local.set', subject)
        if type.is_address:
            self.root(subject)

        # One nested block per HEAD. Leaving a block lands right after it,
        # which is where the code of that HEAD is.
        for label in [end, slain, *reversed(heads)]:
            self.emit('block', label)
        for head, label in zip(node.heads, heads):
            self.emit('local.get', subject)
            self.expr(head.value)
            self.compare('==', type)
            self.emit('br_if', label)
        self.emit('br', slain)
        self.exits.append(('CHOP', end))
        for head in node.heads:
            self.emit('end')
            self.block(head.body)
        self.emit('end')
        self.block(node.slain or [])
        self.exits.pop()
        self.emit('end')

    @contextmanager
    def loop(self):
        """A loop with STOP and SKIP. The body pushes code that runs each time."""
        stop, again, skip = self.label('stop'), self.label('again'), self.label('skip')
        self.emit('block', stop)
        self.emit('loop', again)
        start = len(self.function.body)
        yield stop, skip
        self.emit('br', again)
        self.add_safe_point(start)
        self.emit('end')
        self.emit('end')

    def loop_body(self, stop, skip, body):
        self.emit('block', skip)
        self.exits += [('STOP', stop), ('SKIP', skip)]
        self.block(body)
        del self.exits[-2:]
        self.emit('end')

    def loop_name(self, target):
        if isinstance(target, n.Var):
            symbol = target.symbol
            self.names[symbol] = self.local(target.name, symbol.type.wasm)
            target = n.Name(target.line, target.char_line, target.name)
            target.symbol, target.type = symbol, symbol.type
        return target

    def emit_Prophecy(self, node):
        with self.loop() as (stop, skip):
            self.expr(node.condition)
            self.emit('i32.eqz')
            self.emit('br_if', stop)
            self.loop_body(stop, skip, node.body)

    def emit_Chrono(self, node):
        target = self.loop_name(node.target)
        wasm = target.type.wasm
        future, day = self.local('future', wasm), self.local('day', wasm)

        with self.store(target, node.past):
            self.expr(node.past)
        self.expr(node.future)
        self.emit('local.set', future)
        if node.day:
            self.expr(node.day)
        else:
            self.emit(wasm + '.const', 1.0 if wasm == 'f64' else 1)
        self.emit('local.set', day)
        if wasm == 'f64':
            # 0.1 + 0.1 + 0.1 is a tiny bit more than 0.3. That still counts as
            # FUTURE, so let it go on for a millionth of a step.
            self.emit('local.get', future)
            self.emit('local.get', day)
            self.emit('f64.const', 1e-6)
            self.emit('f64.mul')
            self.emit('f64.add')
            self.emit('local.set', future)

        zero = (wasm + '.const', 0.0 if wasm == 'f64' else 0)
        if node.day and not constant_number(node.day):
            self.emit('local.get', day)
            self.emit(*zero)
            self.never_moves(node, wasm)
        with self.loop() as (stop, skip):
            # Counting up it stops above FUTURE, counting down below it.
            for op in ('gt', 'lt'):
                self.expr(target)
                self.emit('local.get', future)
                self.emit(self.ordered(wasm, op))
            self.emit('local.get', day)
            self.emit(*zero)
            self.emit(self.ordered(wasm, 'gt'))
            self.emit('select')
            self.emit('br_if', stop)
            self.loop_body(stop, skip, node.body)
            with self.temporary(wasm) as following:
                self.expr(target)
                self.emit('local.get', day)
                self.emit(wasm + '.add')
                self.emit('local.tee', following)
                self.expr(target)
                self.never_moves(node, wasm)
                if wasm == 'i64':
                    # Past the last GOLD there is, so past FUTURE too
                    for operand in (lambda: self.expr(target), lambda: self.emit('local.get', day)):
                        self.emit('local.get', following)
                        operand()
                        self.emit('i64.xor')
                    self.emit('i64.and')
                    self.emit('i64.const', 0)
                    self.emit('i64.lt_s')
                    self.emit('br_if', stop)
                with self.store(target):
                    self.emit('local.get', following)

    def never_moves(self, node, wasm):
        """Stop the program when the two values on the stack are the same."""
        self.emit(wasm + '.eq')
        self.emit('if', self.label('never_moves'))
        self.emit('i32.const', FAILURES['DAY_TOO_SMALL'])
        self.position(node.day or node)
        self.emit('i32.const', 0)
        self.emit('call', '$fail')
        self.emit('unreachable')
        self.emit('end')

    def emit_Hermes(self, node):
        source = self.local('source', 'i32')
        self.expr(node.source)
        self.emit('local.set', source)
        self.root(source)
        target = self.loop_name(node.target)
        position = self.local('position', 'i32')
        self.emit('i32.const', 0)
        self.emit('local.set', position)

        with self.loop() as (stop, skip):
            self.emit('local.get', position)
            self.emit('local.get', source)
            self.emit('i32.load')
            self.emit('i32.ge_u')
            self.emit('br_if', stop)
            if node.source.type is SONG:
                with self.temporary('i32') as character:
                    self.emit('local.get', source)
                    self.emit('local.get', position)
                    self.emit('call', '$song_character')
                    self.emit('local.set', character)
                    if calls_quest(target):
                        self.root(character)
                    with self.store(target):
                        self.emit('local.get', character)
                    self.emit('local.get', character)
                    self.emit('i32.load')
            else:
                item = node.source.type.item
                with self.store(target):
                    self.emit('local.get', source)
                    self.emit('local.get', position)
                    self.emit('i32.const', item.size)
                    self.emit('i32.mul')
                    self.emit('i32.add')
                    self.emit(item.wasm + '.load', 8)
                    if item is GOLD and target.type is SILVER:
                        self.convert(node, GOLD, SILVER)
                self.emit('i32.const', 1)
            # The step is on the stack: one item, or the bytes of a character.
            # Move on before the body runs, so SKIP doesn't need to.
            self.emit('local.get', position)
            self.emit('i32.add')
            self.emit('local.set', position)
            self.loop_body(stop, skip, node.body)

    def emit_Jump(self, node):
        self.emit('br', next(label for word, label in reversed(self.exits) if word == node.word))

    def emit_Bestow(self, node):
        if node.value:
            self.expr(node.value)
        self.emit('return')

    # Expressions

    def expr(self, node):
        """Push the value of an expression."""
        getattr(self, 'expr_' + type(node).__name__)(node)

    def operand(self, node, *later):
        """Push a value that is needed after ``later`` has run."""
        self.expr(node)
        if node.type.is_address:
            self.keep(*later)

    def expr_Num(self, node):
        if node.type is GOLD:
            self.emit('i64.const', int(node.text))
        else:
            self.emit('f64.const', float(node.text))

    def expr_Text(self, node):
        self.emit('i32.const', self.song(node.value))

    def expr_Bool(self, node):
        self.emit('i32.const', int(node.value))

    def expr_Nothing(self, node):
        self.emit('i32.const', 0)

    def expr_Name(self, node):
        if node.quest:
            # The QUEST itself is its place in the table of the module
            table, name = self.module.table, self.names[node.quest]
            if name not in table:
                table.append(name)
            self.emit('i32.const', table.index(name) + 1)
            return
        self.emit('global.get' if node.symbol.is_global else 'local.get', self.names[node.symbol])
        if node.symbol.is_global and isinstance(node.type, QuestType):
            # Something above its declaration can already run a QUEST that uses it
            with self.temporary('i32') as quest:
                self.emit('local.tee', quest)
                self.emit('i32.eqz')
                self.emit('if', self.label('no_quest'))
                self.emit('i32.const', FAILURES['NO_QUEST'])
                self.position(node)
                self.emit('i32.const', 0)
                self.emit('call', '$fail')
                self.emit('unreachable')
                self.emit('end')
                self.emit('local.get', quest)

    def address(self, node, *later):
        """Push where a field or array item is, and return the offset to add."""
        if isinstance(node, n.Index):
            later = (node.index, *later)
        self.operand(node.base, *later)
        if isinstance(node, n.Field):
            self.position(node)
            self.emit('call', '$open_chest')
            return node.base.type.fields[node.name].offset
        self.expr(node.index)
        self.emit('i32.const', node.type.size)
        self.position(node.index)
        self.emit('call', '$item_at')
        return 0

    def expr_Field(self, node):
        offset = self.address(node)
        self.emit(node.type.wasm + '.load', offset)

    def expr_Index(self, node):
        if node.base.type is SONG:
            self.operand(node.base, node.index)
            self.expr(node.index)
            self.position(node.index)
            self.emit('call', '$song_at')
        else:
            self.expr_Field(node)

    def expr_Call(self, node):
        if node.callee:
            type = node.callee.type
            call = 'call_indirect', (tuple(p.wasm for p in type.params), type.reward.wasm)
            with self.temporary('i32') as quest:
                self.expr(node.callee)
                self.emit('local.set', quest)
                self.arguments(node)
                if self.file not in LIBRARY:
                    is_remembered = self.remember_call(node)
                    self.emit('local.get', quest)
                    self.emit(*call)
                    if is_remembered:
                        self.forget_call()
                    return
                # The library calls a QUEST that it was given. That one can use
                # the library too, so the line has to be put back afterwards
                with self.temporary('i32') as line, self.temporary('i32') as col:
                    self.emit('global.get', '$call_line')
                    self.emit('local.set', line)
                    self.emit('global.get', '$call_col')
                    self.emit('local.set', col)
                    self.emit('local.get', quest)
                    self.emit(*call)
                    self.emit('local.get', line)
                    self.emit('global.set', '$call_line')
                    self.emit('local.get', col)
                    self.emit('global.set', '$call_col')
            return
        self.arguments(node)
        if node.target:
            is_remembered = self.remember_call(node, node.target)
            self.emit('call', self.names[node.target])
            if is_remembered:
                self.forget_call()
        elif node.name in PRIMITIVES:
            self.convert(node, node.args[0].type, node.type)
        elif node.name == 'GEMINI':
            self.emit('call', '$twin')
        elif node.name == 'ORACLE':
            # The value itself doesn't matter, but working it out can do something
            self.emit('drop')
            self.emit('i32.const', self.song(str(node.args[0].type)))
        else:
            getattr(self, 'native_' + node.name)(node, node.args[0].type)

    def arguments(self, node):
        for index, arg in enumerate(node.args):
            self.operand(arg, *node.args[index + 1:])

    def native_MEASURE(self, node, type):
        if type is SONG:
            self.emit('call', '$song_length')
        else:
            self.emit('i32.load')
            self.emit('i64.extend_i32_u')

    def native_LEAST(self, node, type):
        if type is SILVER:
            self.emit('f64.min' if node.name == 'LEAST' else 'f64.max')
            return
        with self.temporary('i64') as a, self.temporary('i64') as b:
            self.emit('local.set', b)
            self.emit('local.tee', a)
            for operand in (b, a, b):
                self.emit('local.get', operand)
            self.emit('i64.lt_s' if node.name == 'LEAST' else 'i64.gt_s')
            self.emit('select')

    native_GREATEST = native_LEAST

    def native_ABSOLUTE(self, node, type):
        if type is SILVER:
            self.emit('f64.abs')
            return
        with self.temporary('i64') as number:
            self.emit('local.tee', number)
            self.emit('i64.const', 0)
            self.emit('i64.lt_s')
            self.emit('if', self.label('negative'), 'i64')
            self.emit('i64.const', 0)
            self.emit('local.get', number)
            self.operate(node, '-', GOLD)
            self.emit('else')
            self.emit('local.get', number)
            self.emit('end')

    def expr_Convert(self, node):
        self.expr(node.value)
        self.convert(node, node.value.type, node.type)

    def convert(self, node, found, wanted):
        """Turn the value on the stack into another type."""
        if found is wanted:
            return
        if (found, wanted) == (GOLD, SILVER):
            self.emit('f64.convert_i64_s')
        elif found is FATE:
            self.emit('if', self.label('fate'), 'i32')
            self.emit('i32.const', self.song('BLESSED'))
            self.emit('else')
            self.emit('i32.const', self.song('CURSED'))
            self.emit('end')
        elif wanted is SONG:
            self.emit('call', '$gold_to_song' if found is GOLD else '$silver_to_song')
        else:
            if wanted is FATE:
                self.emit('i32.const', self.song('BLESSED'))
                self.emit('i32.const', self.song('CURSED'))
            self.position(node)
            self.emit('call', {
                (SILVER, GOLD): '$silver_to_gold', (SONG, GOLD): '$song_to_gold',
                (SONG, SILVER): '$song_to_silver', (SONG, FATE): '$song_to_fate',
            }[found, wanted])

    def expr_Unary(self, node):
        if node.op == 'NOT':
            self.expr(node.operand)
            self.emit('i32.eqz')
        elif node.type is SILVER:
            self.expr(node.operand)
            self.emit('f64.neg')
        elif isinstance(node.operand, n.Num) and int(node.operand.text) > 0:
            self.emit('i64.const', -int(node.operand.text))
        else:
            self.emit('i64.const', 0)
            self.expr(node.operand)
            self.operate(node, '-', GOLD)

    def expr_Binary(self, node):
        self.operand(node.left, node.right)
        if node.op in ('AND', 'OR'):
            # The right side only runs when the left side didn't decide it.
            self.emit('if', self.label(node.op.lower()), 'i32')
            if node.op == 'AND':
                self.expr(node.right)
                self.emit('else')
                self.emit('i32.const', 0)
            else:
                self.emit('i32.const', 1)
                self.emit('else')
                self.expr(node.right)
            self.emit('end')
            return
        self.expr(node.right)
        if node.op in COMPARE:
            self.compare(node.op, node.right.type if node.left.type is NONE else node.left.type)
        else:
            self.operate(node, node.op, node.type)

    def operate(self, node, op, type):
        """Apply + - * / % ^ to the two values on the stack."""
        if type is SONG:
            self.emit('call', '$song_join')
            return
        name = ARITHMETIC[op]
        if type is SILVER and op in '+-*':
            self.emit('f64.' + name)
        elif type is SILVER and op == '^':
            self.emit('call', '$pow')
        else:
            self.position(node)
            self.emit('call', f'${type}_{name}'.lower())
        if type is SILVER:
            self.position(node)
            self.emit('call', '$silver_check')

    def compare(self, op, type):
        if type is SONG:
            self.emit('call', '$song_compare')
            self.emit('i32.const', 0)
        self.emit(self.ordered(type.wasm, COMPARE[op]))

    def ordered(self, wasm, op):
        """Whole numbers need to be told that they can be below zero."""
        return f'{wasm}.{op}' + ('_s' if wasm != 'f64' and op not in ('eq', 'ne') else '')


def calls_quest(node):
    """True when this runs a QUEST from the program itself."""
    return any(isinstance(part, n.Call) and (part.target or part.callee) for part in n.walk(node))
