# The Mythos language

Everything Mythos can do, with short examples. If you are new, start with the
[tutorial](tutorial.md).

- [Shape of a program](#shape-of-a-program)
- [Types and values](#types-and-values)
- [Variables and constants](#variables-and-constants)
- [Operators](#operators)
- [ECHO and OFFER](#echo-and-offer)
- [Choosing: TRIAL and HYDRA](#choosing-trial-and-hydra)
- [Repeating: CHRONO, HERMES and PROPHECY](#repeating-chrono-hermes-and-prophecy)
- [QUEST: functions](#quest-functions)
- [A QUEST in a variable](#a-quest-in-a-variable)
- [A QUEST for any type](#a-quest-for-any-type)
- [Arrays](#arrays)
- [CHEST: your own types](#chest-your-own-types)
- [GEMINI: a full copy](#gemini-a-full-copy)
- [From one type to another](#from-one-type-to-another)
- [ORACLE: which type is it?](#oracle-which-type-is-it)
- [SUMMON: several files](#summon-several-files)
- [The basics](#the-basics)
- [The libraries](#the-libraries)
- [Safety nets](#safety-nets)
- [Left out on purpose](#left-out-on-purpose)
- [All reserved words](#all-reserved-words)

In the examples, the comment behind an `ECHO` is what it shows.

## Shape of a program

A program starts running in its `OLYMPUS` block. Everything it needs from
outside that block (variables, `CHEST`s and `QUEST`s) is written before it.

```mythos
PANDORA SONG GREETING = "Hail";      ?? this is a comment

QUEST greet(SONG name) |<|
  ECHO(GREETING + ", " + name + "!");
|>|

OLYMPUS |<|
  greet("Athena");
|>|
```

- `|<|` opens a block and `|>|` closes it.
- Statements end with `;`.
- `??` starts a comment that runs to the end of the line. `?*` starts one that
  runs until `*?`, also over several lines.
- Names use letters, digits and `_`, and can't start with a digit. `hero` and
  `Hero` are different names.

## Types and values

| Type | Holds | Examples | Starts as |
| --- | --- | --- | --- |
| `GOLD` | whole numbers | `0`, `42` | `0` |
| `SILVER` | numbers with decimals | `3.14`, `0.5` | `0.0` |
| `SONG` | text | `"Zeus"`, `""` | `""` |
| `FATE` | yes or no | `BLESSED`, `CURSED` | `CURSED` |

- `GOLD` goes from -9223372036854775808 to 9223372036854775807. An answer past
  either end stops the program with an error. Many other languages jump to the
  other end instead, so a very big number suddenly turns negative.
- `SILVER` is a 64-bit floating point number. It is shown with up to 5
  decimals.
- In a `SONG`, write `\n` for a new line, `\t` for a tab, `\"` for a quotation
  mark and `\\` for a backslash.

There are also [arrays](#arrays) and [`CHEST`s](#chest-your-own-types).

A `GOLD` can be used wherever a `SILVER` is needed. Every other change of type
has to be [asked for](#from-one-type-to-another).

## Variables and constants

```mythos
GOLD hp = 100;
GOLD x, y = 2, z;          ?? x and z start as 0
PANDORA SILVER PI = 3.14159;
```

A `PANDORA` can never change after it is declared, so it needs a value. That
also counts for what is inside a `PANDORA` array or `CHEST`, and it can't be
changed under another name either.

A name can be used from its declaration to the end of the block it is in. An
inner block can declare the same name again without touching the outer one.

Change a variable with `=`, or in place with `+=`, `-=`, `*=`, `/=`, `%=` and
`^=`.

## Operators

From the ones that go first to the ones that go last:

| Operators | Meaning |
| --- | --- |
| `( )` | group |
| `^` | power, from right to left: `2 ^ 3 ^ 2` is `2 ^ 9` |
| `-` before a value | negative |
| `*` `/` `%` | multiply, divide, remainder |
| `+` `-` | add, subtract |
| `==` `!=` `<` `>` `<=` `>=` | compare |
| `NOT` | the opposite |
| `AND` | both |
| `OR` | at least one |

```mythos
ECHO(1 + 2 * 3);          ?? 7
ECHO(7 / 2);              ?? 3
ECHO(7 / 2.0);            ?? 3.5
ECHO("hp: " + 7);         ?? hp: 7
ECHO("sum: " + (1 + 2));  ?? sum: 3
```

- `GOLD` divided by `GOLD` drops the decimals. Make one side `SILVER` to keep
  them.
- `+` with a `SONG` on either side joins them as text. It works from left to
  right, so put a sum in parentheses.
- `SONG`s compare in dictionary order, with capital letters before small ones.
- `AND` and `OR` skip their right side when the left side already decides it.

## ECHO and OFFER

`ECHO(value);` shows a line in the terminal. `ECHO();` shows an empty one.

`OFFER(place);` waits for you to type a line and stores it in a variable, a
field or an array item. It has to match the type: a number for `GOLD` and
`SILVER`, `BLESSED` or `CURSED` for `FATE`, and anything for `SONG`.

```mythos
GOLD age;
ECHO("How old are you?");
OFFER(age);
ECHO("Next year you will be " + (age + 1));
```

## Choosing: TRIAL and HYDRA

`TRIAL` runs its block when the condition is `BLESSED`. Add as many `RETRIAL`s
as you like, and a `VERDICT` for when nothing else matched.

```mythos
GOLD hp = 30;
TRIAL (hp > 50) |<|
  ECHO("strong");
|>| RETRIAL (hp > 0) |<|
  ECHO("wounded");
|>| VERDICT |<|
  ECHO("fallen");
|>|
```

The condition has to be a `FATE`. Write `hp != 0`, not just `hp`.

`HYDRA` compares one value with each `HEAD`, and runs the first one that is
equal. `SLAIN` comes last and runs when no `HEAD` was equal.

```mythos
GOLD day = 6;
HYDRA (day) |<|
  HEAD (6):
  HEAD (7):
    ECHO("rest");
    CHOP;
  SLAIN:
    ECHO("work");
|>|
```

Every `HEAD` has to end with `CHOP;`. Forgetting it is an error, so one `HEAD`
never runs into the next by accident. `BESTOW`, `STOP` and `SKIP` can end it too.

A `HEAD` holds a value, not a condition. For something like `day > 5`, use
`TRIAL`.

To give several values the same answer, write their `HEAD`s right after each
other, like 6 and 7 above.

## Repeating: CHRONO, HERMES and PROPHECY

`CHRONO` counts from `PAST` to `FUTURE`, **including both**: `PAST 1 FUTURE 3`
is 1, 2 and 3. `DAY` is the step. It is 1 when left out, and can be negative to
count down.

```mythos
CHRONO (GOLD i PAST 1 FUTURE 3) |<| ECHO(i); |>|            ?? 1 2 3
CHRONO (GOLD i PAST 10 FUTURE 0 DAY -5) |<| ECHO(i); |>|    ?? 10 5 0
```

The loop does the counting, so its body can't change `i`.

`HERMES` visits every item of an array, or every character of a `SONG`.

```mythos
HERMES (SONG letter IN "abc") |<| ECHO(letter); |>|         ?? a b c
```

`PROPHECY` repeats for as long as its condition is `BLESSED`.

```mythos
GOLD hp = 30;
PROPHECY (hp > 0) |<| hp -= 10; |>|
ECHO(hp);                                                   ?? 0
```

`STOP;` leaves the nearest loop. `SKIP;` goes on to its next round.

## QUEST: functions

```mythos
QUEST add(GOLD a, GOLD b) REWARD GOLD |<|
  BESTOW a + b;
|>|

OLYMPUS |<|
  ECHO(add(2, 3));          ?? 5
|>|
```

- `REWARD` is the type it gives back. That can be any type: `GOLD`, `SONG`, your
  own `CHEST`, or an array like `GOLD[]`. Leave it out when there is nothing to
  give back.
- `BESTOW value;` ends the quest and gives the value back. `BESTOW;` ends a
  quest that has no `REWARD`.
- With a `REWARD`, every way through the quest has to reach a `BESTOW`.
- A call gives one value for each parameter, in the same order.
- Quests can call themselves and each other, in any order.
- Numbers, `SONG`s and `FATE`s are copied into the quest. Arrays and `CHEST`s
  are shared, so changes the quest makes to them are still there afterwards.
  Give it a [`GEMINI`](#gemini-a-full-copy) to keep yours as it is.

## A QUEST in a variable

A variable can hold a `QUEST`. Leave out the `( )` to mean the quest itself,
instead of running it.

```mythos
QUEST greet() |<|
  ECHO("Hello!");
|>|

QUEST plus(GOLD a, GOLD b) REWARD GOLD |<|
  BESTOW a + b;
|>|

OLYMPUS |<|
  QUEST hello = greet;
  hello();                   ?? Hello!

  QUEST<GOLD> add = plus;
  ECHO(add(2, 3));           ?? 5
|>|
```

- Between `< >` is what the quest gives back, so it has to be the same as its
  `REWARD`. Leave it out for a quest without a `REWARD`.
- It takes the same values as the quest you put in. Later you can put in another
  one that takes and gives back the same types.
- There is always a quest in it. It can't be empty or `NONE`.

A `CHEST` can keep quests together, like an object with methods:

```mythos
QUEST plus(GOLD a, GOLD b) REWARD GOLD |<| BESTOW a + b; |>|
QUEST times(GOLD a, GOLD b) REWARD GOLD |<| BESTOW a * b; |>|

CHEST Maths |<|
  QUEST<GOLD> add = plus;
  QUEST<GOLD> multiply = times;
|>|

OLYMPUS |<|
  Maths math;
  ECHO(math.add(2, 3));      ?? 5
  ECHO(math.multiply(2, 3)); ?? 6
|>|
```

A quest can also get another quest. Then say what that one takes too:

```mythos
QUEST double(GOLD n) REWARD GOLD |<|
  BESTOW n * 2;
|>|

QUEST change(GOLD list[], QUEST<GOLD> how(GOLD n)) |<|
  CHRONO (GOLD i PAST 0 FUTURE 2) |<|
    list[i] = how(list[i]);
  |>|
|>|

OLYMPUS |<|
  GOLD list[] = {1, 2, 3};
  change(list, double);
  ECHO(list[2]);             ?? 6
|>|
```

A `REWARD` is written the same way, without a name:
`QUEST pick() REWARD QUEST<GOLD>(GOLD n)`.

Not possible: an array of quests, and a quest of [the basics](#the-basics) that
is built in, like `MEASURE`. Call that one in a quest of your own.

## A QUEST for any type

Sometimes a quest does the same for every type. Put a name of your own between
`< >`, like `T`, and use it as a type. Other languages call this a generic.

```mythos
SUMMON "basics";

QUEST last<T>(T list[]) REWARD T |<|
  BESTOW list[MEASURE(list) - 1];
|>|

OLYMPUS |<|
  GOLD numbers[] = {1, 2, 3};
  SONG names[] = {"Ajax", "Nestor"};
  ECHO(last(numbers) + 1);         ?? 4
  ECHO(last(names));               ?? Nestor
|>|
```

You never write what `T` is, because the values you give already say it. The
compiler makes a copy of the quest for each type you use, and checks each copy.
So it is as strict as writing them all yourself:

- `T` is one type at a time. With `QUEST same<T>(T a, T b)`, `same(1, "a")` is an
  error.
- Something that doesn't work for a type is an error too, such as dividing a
  `SONG`. The message tells which type it was, and which line asked for it.
- Every name between the `< >` has to be the type of a parameter.
- You can have more of them: `QUEST swap<T, U>(T a, U b)`.
- A variable can't hold a quest like this, because it isn't one quest.

With [`ORACLE`](#oracle-which-type-is-it) you can do something else for some
types. The other parts are left out of that copy, so they don't have to fit:

```mythos
CHEST Hero |<|
  SONG name = "Ajax";
|>|

QUEST describe<T>(T x) REWARD SONG |<|
  HYDRA (ORACLE(x)) |<|
    HEAD ("GOLD"):
      BESTOW "a number, and the next one is " + (x + 1);
    HEAD ("Hero"):
      BESTOW "a hero named " + x.name;
    SLAIN:
      BESTOW "a " + ORACLE(x);
  |>|
|>|

OLYMPUS |<|
  Hero ajax;
  ECHO(describe(4));               ?? a number, and the next one is 5
  ECHO(describe(ajax));            ?? a hero named Ajax
  ECHO(describe(2.5));             ?? a SILVER
|>|
```

## Arrays

```mythos
GOLD scores[3];                          ?? holds 0 0 0
GOLD primes[4] = {2, 3, 5};              ?? holds 2 3 5 0
GOLD odds[] = {1, 3, 5};                 ?? the size comes from the values
GOLD grid[2][3] = {{1, 2, 3}, {4, 5, 6}};
GOLD row[] = grid[1];                    ?? another name for that part of grid

scores[0] = primes[2];
ECHO(scores[0]);                         ?? 5
ECHO(odds[2]);                           ?? 5
ECHO(grid[1][0]);                        ?? 4
```

- Counting starts at 0. Using an item that isn't there stops the program.
- The size can be any `GOLD`, also one worked out while running, and can't
  change afterwards. [`MEASURE`](#the-basics) tells how many items there are.
- A quest takes an array of any size with empty brackets:
  `QUEST sum(GOLD numbers[])`.
- A quest gives back a whole array with `[]` after the type in its `REWARD`, or
  `[][]` for an array of arrays:

```mythos
QUEST squares(GOLD size) REWARD GOLD[] |<|
  GOLD found[size];
  CHRONO (GOLD i PAST 0 FUTURE size - 1) |<| found[i] = i * i; |>|
  BESTOW found;
|>|

OLYMPUS |<|
  GOLD list[] = squares(5);
  ECHO(list[4]);            ?? 16
|>|
```

## CHEST: your own types

A `CHEST` groups values under one name. Its fields can have starting values.

```mythos
CHEST Weapon |<|
  SONG name = "sword";
|>|

CHEST Hero |<|
  SONG name;
  GOLD hp = 100;
  Weapon weapon;
|>|

OLYMPUS |<|
  Hero ajax;                 ?? makes a new Hero, with its own Weapon
  ajax.name = "Ajax";
  ajax.weapon.name = "axe";

  Hero same = ajax;          ?? not a copy: both names are the same Hero
  same.hp = 50;
  ECHO(ajax.hp);             ?? 50
|>|
```

An array can hold them too, and every item starts as a new one:

```mythos
CHEST Hero |<|
  SONG name;
  GOLD hp = 100;
|>|

QUEST makeTeam() REWARD Hero[] |<|
  Hero team[2];
  team[0].name = "Ajax";
  team[1].name = "Nestor";
  BESTOW team;
|>|

OLYMPUS |<|
  Hero team[] = makeTeam();
  team[1].hp = 40;
  HERMES (Hero hero IN team) |<|
    ECHO(hero.name + " " + hero.hp);    ?? Ajax 100 Nestor 40
  |>|
|>|
```

`NONE` means "no chest". Use it for a `CHEST` with a field of its own kind,
which would otherwise never stop making new ones:

```mythos
CHEST Node |<|
  GOLD value;
  Node next = NONE;
|>|
```

Check with `node.next != NONE` before using a field that can be `NONE`.

## GEMINI: a full copy

`=` gives a `CHEST` or an array a second name. `GEMINI` makes a second one, with
its own copy of everything inside. After that, changing one doesn't change the
other. It is named after the twins Castor and Pollux.

```mythos
CHEST Hero |<|
  GOLD hp = 100;
  GOLD bag[2];
|>|

OLYMPUS |<|
  Hero ajax;
  Hero second = GEMINI(ajax);
  second.hp = 1;
  second.bag[0] = 5;
  ECHO(ajax.hp);                  ?? 100
  ECHO(ajax.bag[0]);              ?? 0

  GOLD scores[] = {30, 10, 20};
  GOLD backup[] = GEMINI(scores);
  scores[0] = 0;
  ECHO(backup[0]);                ?? 30
|>|
```

- It always works, without a `SUMMON`.
- Numbers, `SONG`s and `FATE`s don't need it: `=` already copies those.
- The copy of a `PANDORA` can change, the `PANDORA` itself still can't.
- When two parts lead to the same `CHEST`, they still do in the copy. So a list
  that goes round in a circle can be copied too.

## From one type to another

Use the name of a type like a quest to turn a value into that type.

```mythos
ECHO(GOLD("42") + 1);           ?? 43
ECHO(GOLD(3.9));                ?? 3
ECHO(SILVER(7) / 2);            ?? 3.5
ECHO(SONG(4) + SONG(2));        ?? 42
ECHO(NOT FATE("BLESSED"));      ?? CURSED
```

| Write | It takes |
| --- | --- |
| `GOLD(x)` | a `SONG`, or a `SILVER`, which loses its decimals |
| `SILVER(x)` | a `SONG` or a `GOLD` |
| `SONG(x)` | a `GOLD`, `SILVER` or `FATE` |
| `FATE(x)` | a `SONG`, `BLESSED` or `CURSED` |

A `SONG` that isn't what you ask for, as in `GOLD("many")`, stops the program.

`word[0]` is the first character of a `SONG`. The characters of a `SONG` can be
read but not changed.

## ORACLE: which type is it?

`ORACLE(x)` gives the type of a value as a `SONG`, like `typeof` in JavaScript.

```mythos
CHEST Hero |<|
  GOLD hp = 100;
|>|

OLYMPUS |<|
  Hero ajax;
  GOLD scores[3];
  ECHO(ORACLE(5));                 ?? GOLD
  ECHO(ORACLE(5 / 2.0));           ?? SILVER
  ECHO(ORACLE(ajax));              ?? Hero
  ECHO(ORACLE(scores));            ?? GOLD[]
  ECHO(ORACLE(ajax.hp) == "GOLD"); ?? BLESSED
|>|
```

It tells the type that something was declared with. So a `Hero` that is `NONE`
right now is still a `Hero`.

## SUMMON: several files

`SUMMON "arena";` brings in the `CHEST`s, `QUEST`s and variables of
`arena.myth`, another file in your list of files. Write it at the top, before
anything else.

```mythos
?? arena.myth
CHEST Hero |<|
  SONG name;
  GOLD hp = 100;
|>|

QUEST hit(Hero hero, GOLD damage) |<|
  hero.hp -= damage;
|>|
```

```mythos
?? main.myth
SUMMON "arena";

OLYMPUS |<|
  Hero ajax;
  hit(ajax, 30);
  ECHO(ajax.hp);        ?? 70
|>|
```

- Every file has its own names. `arena` and `party` can both have a `QUEST hit`,
  and each one uses its own.
- A file that summons both can't use `hit`, because it could mean either one.
  Give one of the files [a short name](#a-short-name-with-as).
- When your file has a `hit` too, `hit` means yours. The editor warns you that it
  hides the other one.
- A file can only use what is in the files it summons itself. When `main`
  summons `arena`, and `arena` summons `weapons`, then `main` needs its own
  `SUMMON "weapons";` to use what is in there.
- Two files can't summon each other. Move what both need to a third file.
- An `OLYMPUS` in a file that is summoned doesn't run.

### A short name with AS

With `AS`, you write the short name in front of everything from that file.
You always see where something comes from, and two files can have the same names.

```mythos
?? party.myth
QUEST hit() REWARD SONG |<|
  BESTOW "Boom!";       ?? here it is about drums
|>|
```

```mythos
?? battle.myth
SUMMON "arena" AS a;
SUMMON "party" AS p;

OLYMPUS |<|
  a.Hero ajax;
  a.hit(ajax, 30);
  ECHO(ajax.hp);        ?? 70
  ECHO(p.hit());        ?? Boom!
|>|
```

Without `AS`, everything keeps its own name, as in `hit(ajax, 30)`. Both ways
are fine, and one file can use both.

### Folders

A file can be in a folder. Write a dot where the folder ends, and use the whole
name to call what is in it. This is how you make a library of your own:

```mythos
?? tools/text.myth
QUEST shout(SONG text) REWARD SONG |<|
  BESTOW text + "!";
|>|
```

```mythos
SUMMON "tools.text";

OLYMPUS |<|
  ECHO(tools.text.shout("Hail"));       ?? Hail!
|>|
```

On the page, type `tools/text` as the name of the new file. The example **dice**
is a game with a library like this. A file in a folder always needs its whole
name, or [a short name](#a-short-name-with-as): after
`SUMMON "tools.text" AS t;` you write `t.shout("Hail")`.

## The basics

`SUMMON "basics";` brings in the quests that most programs need. The file comes
with Mythos, and you can read it in the editor under **Library**.

```mythos
SUMMON "basics";

OLYMPUS |<|
  GOLD scores[] = {30, 10, 20};
  SORT(scores);
  ECHO(scores[0]);              ?? 10
  ECHO(TOTAL(scores));          ?? 60
  ECHO(MEASURE("Zeus"));        ?? 4
  ECHO(ROUND(2.5));             ?? 3
|>|
```

| Quest | Gives back |
| --- | --- |
| `MEASURE(x)` | how many items an array has, or characters a `SONG` has |
| `LEAST(a, b)`, `GREATEST(a, b)` | the smallest or the biggest of two numbers |
| `ABSOLUTE(x)` | the number without its minus sign |
| `ROUND(number)` | the nearest `GOLD`. Halves go away from 0 |
| `ROOT(number)` | the square root |
| `TOTAL(numbers)` | everything in a `GOLD` array added up |
| `FIND(numbers, wanted)` | where a number is in a `GOLD` array, or -1 |
| `SORT(numbers)` | nothing. It puts a `GOLD` array in order |
| `REPEAT(text, times)` | the same text a number of times |

## The libraries

These come with Mythos too, in a folder named `std`. You can read them in the
editor under **Library**. A `CHEST` or `QUEST` in there without a comment is only
for the library itself.

```mythos
SUMMON "std.string";
SUMMON "std.list" AS list;
SUMMON "std.math" AS math;

OLYMPUS |<|
  SONG names[] = std.string.split("Zeus,Hera,Ares", ",");
  list.sort(names);
  ECHO(std.string.join(names, " "));    ?? Ares Hera Zeus
  ECHO(math.round(math.PI * 100));      ?? 314
|>|
```

**`std.string`**, for text

| Quest | Gives back |
| --- | --- |
| `upper(text)`, `lower(text)` | the text in capitals, or without them |
| `trim(text)` | the text without the spaces around it |
| `find(text, piece)` | where the piece starts, or -1 |
| `contains`, `starts`, `ends(text, piece)` | whether it is in there, at the start or at the end |
| `replace(text, old, new)` | the text with every `old` changed |
| `part(text, start, size)` | a piece of the text |
| `repeat(text, times)` | the same text a number of times |
| `split(text, separator)`, `join(pieces, separator)` | an array of pieces, and back |
| `characters(text)` | an array with every character |
| `code(text)`, `letter(code)` | the Unicode number of a character, and back |

**`std.list`**, for arrays of any type

| Quest | What it does |
| --- | --- |
| `sort(list)`, `reverse(list)` | changes the order of the array itself |
| `sortBy(list, isFirst)` | sorts with your own quest, which says if `a` comes before `b` |
| `swap(list, a, b)` | changes the places of two items |
| `copy(from, to)` | copies items into another array |
| `find(list, item)`, `contains(list, item)` | the place of an item or -1, and whether it is there |
| `add(list, item)`, `without(list, place)`, `part(list, start, size)` | gives a new array |
| `change(list, how)` | a new array, with what `how` gives for every item |
| `keep(list, wanted)` | a new array, with the items that `wanted` is `BLESSED` for |

**`std.math`**, for numbers: `PI`, `E`, `root`, `floor`, `ceiling`, `round`,
`sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `angle(y, x)`, `log`, `log10`,
`degrees`, `radians`, `divisor(a, b)` and `prime(n)`.

**`std.random`**, for luck: `number(low, high)`, `chance()`, `coin()`,
`pick(list)` and `shuffle(list)`.

**`std.time`**: `now()`, `today()`, `clock()` in milliseconds, `sleep(milliseconds)`,
`weekday(date)`, `days(start, end)` and `later(date, days)`. A date is a `SONG`
like `"2026-12-31"`.

**`std.json`** reads JSON, the text that websites answer with. A path has a dot
between every name or number:

```mythos
SUMMON "std.json";

OLYMPUS |<|
  SONG hero = "{\"name\": \"Ajax\", \"arms\": [\"spear\", \"shield\"]}";
  ECHO(std.json.get(hero, "name"));       ?? Ajax
  ECHO(std.json.get(hero, "arms.1"));     ?? shield
  ECHO(std.json.size(hero, "arms"));      ?? 2
  ECHO(std.json.has(hero, "ship"));       ?? CURSED
|>|
```

`std.json.quote(text)` makes a text ready to put in JSON.

**`std.files`** reads and writes text files:

```mythos
SUMMON "std.files";

OLYMPUS |<|
  std.files.write("heroes.txt", "Ajax\n");
  std.files.append("heroes.txt", "Circe\n");
  HERMES (SONG name IN std.files.lines("heroes.txt")) |<|
    ECHO("Hail " + name);
  |>|
  ECHO(std.files.exists("monsters.txt"));
|>|
```

There are also `read(path)` for the whole text, `remove(path)`, and
`list(folder)` with the names in a folder, `""` for the one you are in.

**`std.http`** asks something of a website, with `get(address)`,
`post(address, text)`, `status(address)` and `encode(text)`. It works with the
`myth` command, and is turned off on the page:

```
SUMMON "std.http";

OLYMPUS |<|
  ECHO(std.http.get("https://example.com"));
|>|
```

**`std.os`** has `name()`, `folder()`, `variable(name)` and `stop(why)`, which
ends the program with a message.

### A QUEST without a block

When you read a library, you see two kinds of quests. Most have a block, and that
is all there is to them: plain Mythos, like you could write. A few end in `;`:

```
QUEST folder() REWARD SONG;
```

Mythos can't look at your computer by itself, so somebody else has to do this one.
The line only says what it needs and what it gives back.

| Quest | Who does it, while your program runs |
| --- | --- |
| `std.files.read`, `std.os.folder`, `std.time.now`, `std.http.get` and the others that need the computer | Node.js, in `myth/runner/computer.mjs` |
| `std.random.number`, `std.random.chance` | Node.js, in `myth/runner/mythos.mjs` |
| `std.math.root`, `floor`, `ceiling`, `round`, `std.string.code`, `encode`, `std.os.stop` | instructions of WebAssembly, that the compiler puts in your program |

So the compiler, which is written in Rust, does none of them. It only writes down
in the program: call `std.os.folder` here. The top of every library says where its
own ones are. In a file of yours, every quest needs a block.

### What a program can reach

A program can be someone else's, so it can't do everything.

- **With the `myth` command** it can only use files in the folder that you run it
  from, and in the folders in there. Names that start with a dot are off limits,
  because files like `.env` often have secrets. So are the settings of your
  computer, `std.os.variable`. If you trust the program, add `--trust`:
  `myth hello.myth --run --trust`.
- **On the page** its files are kept in your browser, and never written on the
  server. It can't use the internet or any setting.

## Safety nets

Mythos looks a lot like C. The difference is what happens when something is
wrong: Mythos tells you, with the line, and never goes on with a wrong value.

**Before it runs**, the compiler refuses

- values of the wrong type, and names that don't exist
- a condition that isn't a `FATE`, such as `TRIAL (x = 1)`
- changing a `PANDORA`, or the counter of a `CHRONO`
- a quest with a `REWARD` that can end without a `BESTOW`
- a `HEAD` that can end without a `CHOP`

**It warns** about programs that run but probably don't do what you mean, such
as a variable that is never used, code that can never run, or an array item that
doesn't exist.

**While it runs**, the program stops with an explanation instead of

- using an item outside an array, or a field of `NONE`
- dividing by zero, or going past the ends of `GOLD` or `SILVER`
- running out of memory, or of room for quests that call themselves

A variable always has a value: one without `=` starts as in the
[table of types](#types-and-values).

### Memory

There is nothing to free. The program finds the `SONG`s, arrays and `CHEST`s
that nothing can reach any more by itself, and uses their space again.
Something you can still reach is never taken away. A program can have up to
256 MB in use at the same time.

## Left out on purpose

Mythos stays small. These exist in C, but Mythos has one clear way to do the
same.

**`x++` and `x--`** are only short for adding or subtracting 1, so write that:

```mythos
GOLD x = 5;
x += 1;
ECHO(x);          ?? 6
```

**`do while`** is a `PROPHECY` that checks at the end of its block:

```mythos
GOLD x = 100;
PROPHECY (BLESSED) |<|
  ECHO(x);        ?? 100
  x += 1;
  TRIAL (x > 10) |<| STOP; |>|
|>|
```

**`a ? b : c`** is a `TRIAL` with a `VERDICT`:

```mythos
GOLD hp = 30;
SONG state = "fine";
TRIAL (hp < 50) |<| state = "wounded"; |>|
ECHO(state);      ?? wounded
```

**Two functions with one name** (overloading) isn't possible. Every quest in a
file has its own name, so `addGold` and `addSong`. When both do the same,
[one quest for any type](#a-quest-for-any-type) is shorter.

**`enum`** is a few `PANDORA`s, or a `SONG`, which a `HYDRA` can compare too:

```mythos
PANDORA GOLD NORTH = 0;
PANDORA GOLD SOUTH = 1;
```

**Pointers** (`*p` and `&x`) don't exist. A `CHEST` or an array is shared with
the quest you give it to, so the quest can change it:

```mythos
QUEST heal(GOLD hps[]) |<|
  hps[0] = 100;
|>|

OLYMPUS |<|
  GOLD hps[] = {10, 20};
  heal(hps);
  ECHO(hps[0]);   ?? 100
|>|
```

**`malloc` and `free`** aren't needed. Declaring something makes room for it,
and [the rest goes by itself](#memory).

## All reserved words

| Word | In other languages | Word | In other languages |
| --- | --- | --- | --- |
| `AND` | and | `NOT` | not |
| `AS` | as, in an import | `OFFER` | input |
| `BESTOW` | return | `OLYMPUS` | main |
| `BLESSED` | true | `OR` | or |
| `CHEST` | struct | `ORACLE` | typeof |
| `CHOP` | break, in a switch | `PANDORA` | const |
| `CHRONO` | for | `PAST` | from, in a for |
| `CURSED` | false | `PROPHECY` | while |
| `DAY` | step, in a for | `QUEST` | function |
| `ECHO` | print | `RETRIAL` | else if |
| `FATE` | bool | `REWARD` | return type |
| `FUTURE` | to, in a for | `SILVER` | float |
| `GEMINI` | deep copy | `SKIP` | continue |
| `GOLD` | int | `SLAIN` | default |
| `HEAD` | case | `SONG` | string |
| `HERMES` | for each | `STOP` | break, in a loop |
| `HYDRA` | switch | `SUMMON` | import |
| `IN` | in, in a for each | `TRIAL` | if |
| `NONE` | null | `VERDICT` | else |
