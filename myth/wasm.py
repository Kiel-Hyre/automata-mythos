"""
WebAssembly output: holds a module as plain lists and writes it either as the
binary format (.wasm, what browsers run) or the text format (.wat, for people).

An instruction is a tuple such as ``('i32.const', 4)`` or ``('br_if', '$stop')``.
Functions, globals, locals and labels are used by name. The binary format only
knows numbers, so names are looked up when the module is encoded.
"""
import struct

TYPES = {'i32': 0x7F, 'i64': 0x7E, 'f64': 0x7C}
PAGE = 65536

# Instructions without anything after them
PLAIN = {
    'unreachable': 0x00, 'else': 0x05, 'end': 0x0B, 'return': 0x0F, 'drop': 0x1A,
    'select': 0x1B,
    'i32.eqz': 0x45, 'i32.eq': 0x46, 'i32.ne': 0x47, 'i32.lt_s': 0x48, 'i32.lt_u': 0x49,
    'i32.gt_s': 0x4A, 'i32.gt_u': 0x4B, 'i32.le_s': 0x4C, 'i32.le_u': 0x4D,
    'i32.ge_s': 0x4E, 'i32.ge_u': 0x4F,
    'i64.eqz': 0x50, 'i64.eq': 0x51, 'i64.ne': 0x52, 'i64.lt_s': 0x53, 'i64.lt_u': 0x54,
    'i64.gt_s': 0x55, 'i64.gt_u': 0x56, 'i64.le_s': 0x57, 'i64.le_u': 0x58,
    'i64.ge_s': 0x59, 'i64.ge_u': 0x5A,
    'f64.eq': 0x61, 'f64.ne': 0x62, 'f64.lt': 0x63, 'f64.gt': 0x64, 'f64.le': 0x65,
    'f64.ge': 0x66,
    'i32.add': 0x6A, 'i32.sub': 0x6B, 'i32.mul': 0x6C, 'i32.and': 0x71, 'i32.or': 0x72,
    'i32.shl': 0x74, 'i32.shr_u': 0x76,
    'i64.add': 0x7C, 'i64.sub': 0x7D, 'i64.mul': 0x7E, 'i64.div_s': 0x7F, 'i64.div_u': 0x80,
    'i64.rem_s': 0x81, 'i64.rem_u': 0x82, 'i64.and': 0x83,
    'i64.or': 0x84, 'i64.xor': 0x85, 'i64.shr_u': 0x88,
    'f64.abs': 0x99, 'f64.neg': 0x9A, 'f64.ceil': 0x9B, 'f64.floor': 0x9C, 'f64.trunc': 0x9D,
    'f64.nearest': 0x9E, 'f64.sqrt': 0x9F, 'f64.add': 0xA0, 'f64.sub': 0xA1, 'f64.mul': 0xA2, 'f64.div': 0xA3,
    'f64.min': 0xA4, 'f64.max': 0xA5, 'f64.copysign': 0xA6,
    'i32.wrap_i64': 0xA7, 'i64.extend_i32_u': 0xAD, 'i64.trunc_f64_s': 0xB0,
    'f64.convert_i64_s': 0xB9,
}
LOADS = {
    'i32.load': 0x28, 'i64.load': 0x29, 'f64.load': 0x2B, 'i32.load8_u': 0x2D,
    'i32.store': 0x36, 'i64.store': 0x37, 'f64.store': 0x39, 'i32.store8': 0x3A,
}
ALIGN = {'i32.load8_u': 0, 'i32.store8': 0, 'i32.load': 2, 'i32.store': 2}
MEMORY = {
    'memory.size': b'\x3F\x00', 'memory.grow': b'\x40\x00',
    'memory.copy': b'\xFC\x0A\x00\x00', 'memory.fill': b'\xFC\x0B\x00',
}
BLOCKS = {'block': 0x02, 'loop': 0x03, 'if': 0x04}
BRANCHES = {'br': 0x0C, 'br_if': 0x0D}
VARIABLES = {
    'local.get': 0x20, 'local.set': 0x21, 'local.tee': 0x22,
    'global.get': 0x23, 'global.set': 0x24,
}


def unsigned(value):
    out = bytearray()
    while True:
        value, byte = value >> 7, value & 0x7F
        out.append(byte | 0x80 if value else byte)
        if not value:
            return bytes(out)


def signed(value):
    out = bytearray()
    while True:
        value, byte = value >> 7, value & 0x7F
        done = value == (-1 if byte & 0x40 else 0)
        out.append(byte if done else byte | 0x80)
        if done:
            return bytes(out)


def vector(items):
    return unsigned(len(items)) + b''.join(items)


def sized(data):
    return unsigned(len(data)) + data


def section(number, data):
    return bytes([number]) + sized(data)


class Function:
    def __init__(self, name, params=(), result=None):
        self.name = name
        self.params = list(params)  # (name, type)
        self.result = result
        self.locals = []  # (name, type)
        self.body = []

    @property
    def signature(self):
        return tuple(t for _, t in self.params), self.result


class Module:
    def __init__(self, memory=1 << 28):
        self.imports = []  # (module, field, Function)
        self.functions = []
        self.globals = []  # (name, type, first value)
        self.exports = []  # (public name, function name)
        self.data = []  # (address, bytes)
        self.table = []  # functions that call_indirect can choose from, by place from 1 on
        self.start = 0  # where the memory that isn't spoken for begins
        self.max_pages = memory // PAGE

    def pages(self):
        """Enough memory to begin with, at least one page is free."""
        return self.start // PAGE + 2

    def leave_out_unused(self):
        """Only keep the functions and globals that the exports need."""
        functions = {f.name: f for _, _, f in self.imports}
        functions.update((f.name, f) for f in self.functions)
        used, waiting = set(), [name for _, name in self.exports] + self.table
        while waiting:
            name = waiting.pop()
            if name not in used:
                used.add(name)
                waiting += [i[1] for i in functions[name].body if i[0] == 'call']
        self.imports = [i for i in self.imports if i[2].name in used]
        self.functions = [f for f in self.functions if f.name in used]
        names = {i[1] for f in self.functions for i in f.body if i[0].startswith('global.')}
        self.globals = [g for g in self.globals if g[0] in names]

    # Binary format

    def encode(self):
        functions = [f for _, _, f in self.imports] + self.functions
        self.function_ids = {f.name: i for i, f in enumerate(functions)}
        self.global_ids = {name: i for i, (name, _, _) in enumerate(self.globals)}
        signatures = list(dict.fromkeys([f.signature for f in functions] + [
            i[1] for f in self.functions for i in f.body if i[0] == 'call_indirect']))
        self.signature_ids = {signature: i for i, signature in enumerate(signatures)}

        def types(names):
            return vector([bytes([TYPES[t]]) for t in names])

        def index(f):
            return unsigned(self.signature_ids[f.signature])

        out = b'\0asm' + struct.pack('<I', 1)
        out += section(1, vector([
            b'\x60' + types(params) + types([result] if result else [])
            for params, result in signatures]))
        out += section(2, vector([
            sized(module.encode()) + sized(field.encode()) + b'\x00' + index(f)
            for module, field, f in self.imports]))
        out += section(3, vector([index(f) for f in self.functions]))
        if self.table:
            out += section(4, vector([b'\x70\x00' + unsigned(len(self.table) + 1)]))
        out += section(5, vector([b'\x01' + unsigned(self.pages()) + unsigned(self.max_pages)]))
        out += section(6, vector([
            bytes([TYPES[type], 1]) + self.instruction((type + '.const', value), []) + b'\x0B'
            for _, type, value in self.globals]))
        out += section(7, vector([sized(b'memory') + b'\x02\x00'] + [
            sized(public.encode()) + b'\x00' + unsigned(self.function_ids[name])
            for public, name in self.exports]))
        if self.table:
            out += section(9, vector([b'\x00\x41\x01\x0B' + vector(
                [unsigned(self.function_ids[name]) for name in self.table])]))
        out += section(10, vector([sized(self.code(f)) for f in self.functions]))
        out += section(11, vector([
            b'\x00\x41' + signed(address) + b'\x0B' + sized(data)
            for address, data in self.data]))
        # Function names, so browser developer tools can show them
        names = vector([
            unsigned(i) + sized(f.name[1:].encode()) for i, f in enumerate(functions)])
        out += section(0, sized(b'name') + b'\x01' + sized(names))
        return out

    def code(self, function):
        self.local_ids = {
            name: i for i, (name, _) in enumerate(function.params + function.locals)}
        out = vector([b'\x01' + bytes([TYPES[t]]) for _, t in function.locals])
        labels = []
        return out + b''.join(
            self.instruction(i, labels) for i in function.body) + b'\x0B'

    def instruction(self, instruction, labels):
        op, *args = instruction
        if op in BLOCKS:
            labels.append(args[0])
            result = args[1] if len(args) > 1 else None
            return bytes([BLOCKS[op], TYPES[result] if result else 0x40])
        if op in PLAIN:
            if op == 'end':
                labels.pop()
            return bytes([PLAIN[op]])
        if op in BRANCHES:
            return bytes([BRANCHES[op]]) + unsigned(labels[::-1].index(args[0]))
        if op in VARIABLES:
            ids = self.local_ids if op.startswith('local') else self.global_ids
            return bytes([VARIABLES[op]]) + unsigned(ids[args[0]])
        if op == 'call':
            return b'\x10' + unsigned(self.function_ids[args[0]])
        if op == 'call_indirect':
            return b'\x11' + unsigned(self.signature_ids[args[0]]) + b'\x00'
        if op == 'i32.const':
            return b'\x41' + signed(args[0])
        if op == 'i64.const':
            return b'\x42' + signed(args[0])
        if op == 'f64.const':
            return b'\x44' + struct.pack('<d', args[0])
        if op in LOADS:
            return bytes([LOADS[op], ALIGN.get(op, 3)]) + unsigned(args[0] if args else 0)
        return MEMORY[op]

    # Text format

    def text(self):
        out = ['(module']
        for module, field, f in self.imports:
            out.append(f'  (import "{module}" "{field}" (func {f.name}{self.header(f)}))')
        if self.table:
            out.append(f'  (table {len(self.table) + 1} funcref)')
        out.append(f'  (memory (export "memory") {self.pages()} {self.max_pages})')
        for name, type, value in self.globals:
            out.append(f'  (global {name} (mut {type}) ({type}.const {value}))')
        for public, name in self.exports:
            out.append(f'  (export "{public}" (func {name}))')
        if self.table:
            out.append(f'  (elem (i32.const 1) {" ".join(self.table)})')
        for address, data in self.data:
            out.append(f'  (data (i32.const {address}) "{escape(data)}")')
        for f in self.functions:
            out.append(f'  (func {f.name}{self.header(f)}')
            out.extend(f'    (local {name} {type})' for name, type in f.locals)
            depth = 2
            for op, *args in f.body:
                if op in ('end', 'else'):
                    depth -= 1
                out.append('  ' * depth + self.line(op, args))
                if op in BLOCKS or op == 'else':
                    depth += 1
            out.append('  )')
        return '\n'.join(out + [')', ''])

    def header(self, f):
        out = ''.join(f' (param {name} {type})' for name, type in f.params)
        return out + (f' (result {f.result})' if f.result else '')

    def line(self, op, args):
        if op in BLOCKS:
            result = f' (result {args[1]})' if len(args) > 1 and args[1] else ''
            return f'{op} {args[0]}{result}'
        if op == 'call_indirect':
            params, result = args[0]
            return op + ''.join(f' (param {type})' for type in params) + (
                f' (result {result})' if result else '')
        if op in LOADS:
            return f'{op} offset={args[0]}' if args and args[0] else op
        return ' '.join([op, *map(str, args)])


def escape(data):
    return ''.join(
        chr(b) if 32 <= b < 127 and b not in b'"\\' else f'\\{b:02x}' for b in data)
