"""
The types a Mythos value can have.
"""


class Type:
    """A built-in type. ``wasm`` is how one value is held in WebAssembly."""

    def __init__(self, name, wasm='i32'):
        self.name = name
        self.wasm = wasm

    @property
    def size(self):
        """Bytes one value takes inside an array or a CHEST."""
        return 4 if self.wasm == 'i32' else 8

    def __str__(self):
        return self.name


GOLD = Type('GOLD', 'i64')
SILVER = Type('SILVER', 'f64')
SONG = Type('SONG')
FATE = Type('FATE')
NONE = Type('NONE')
NOTHING = Type('nothing', None)  # what a QUEST without REWARD gives back
UNKNOWN = Type('unknown')  # after an error, to avoid reporting it twice

PRIMITIVES = {t.name: t for t in (GOLD, SILVER, SONG, FATE)}


class ArrayType(Type):
    def __init__(self, item):
        super().__init__(f'{item}[]')
        self.item = item

    def __eq__(self, other):
        return isinstance(other, ArrayType) and self.item == other.item

    def __hash__(self):
        return hash(('array', self.item))


class ChestType(Type):
    def __init__(self, name):
        super().__init__(name)
        self.fields = {}  # name -> FieldInfo, filled in by the checker
        self.byte_size = 0


class FieldInfo:
    def __init__(self, var, type, offset):
        self.var = var
        self.type = type
        self.offset = offset
        self.constant = var.constant


def array_of(item, depth):
    for _ in range(depth):
        item = ArrayType(item)
    return item
