"""
The types a Mythos value can have.
"""


class Type:
    """A built-in type. ``wasm`` is how one value is held in WebAssembly."""

    def __init__(self, name, wasm='i32'):
        self.name = name
        self.wasm = wasm

    @property
    def is_address(self):
        """Is a value of this type the address of a block of memory?"""
        return self is SONG or isinstance(self, (ArrayType, ChestType))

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


class QuestType(Type):
    """A QUEST that a variable holds. In WebAssembly that is its place in the
    table of the module. Place 0 is empty."""

    def __init__(self, params, reward):
        self.short = 'QUEST' if reward is NOTHING else f'QUEST<{reward}>'
        super().__init__(f"{self.short}({', '.join(map(str, params))})")
        self.params = params
        self.reward = reward

    def __eq__(self, other):
        return isinstance(other, QuestType) and (
            self.params == other.params and self.reward == other.reward)

    def __hash__(self):
        return hash(('quest', tuple(self.params), self.reward))


class ChestType(Type):
    def __init__(self, chest, name):
        super().__init__(name)  # as messages show it
        self.chest = chest
        self.fields = {}  # name -> FieldInfo, filled in by the checker
        # Filled in by place_fields, see runtime.py for what it looks like
        self.byte_size = 0
        self.address_count = 0

    def place_fields(self):
        """Give each field its place. Addresses go first, because then the
        collector only needs to know how many there are."""
        self.address_count = sum(f.type.is_address for f in self.fields.values())
        offset = 8 if self.address_count else 0
        for field in sorted(self.fields.values(), key=lambda f: not f.type.is_address):
            field.offset = -(-offset // field.type.size) * field.type.size
            offset = field.offset + field.type.size
        self.byte_size = offset


class FieldInfo:
    def __init__(self, var, type):
        self.var = var
        self.type = type
        self.offset = 0
        self.constant = var.constant


def innermost(type):
    """The type of what is in an array, also when that has arrays in it."""
    while isinstance(type, ArrayType):
        type = type.item
    return type


def depth(type):
    """How many [] a type has."""
    return 1 + depth(type.item) if isinstance(type, ArrayType) else 0


def array_of(item, depth):
    for _ in range(depth if item is not UNKNOWN else 0):
        item = ArrayType(item)
    return item
