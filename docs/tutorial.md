# Your first myths

A short walk through Mythos. Type each program into the editor and press
**Run**. In the **Guide** tab of the page, **Open in editor** does the typing.

## 1. Say something

```mythos
OLYMPUS |<|
  ECHO("Hello from Olympus!");
|>|
```

Every program starts in `OLYMPUS`. The `|<|` and `|>|` around it hold a block
together, like `{` and `}` in other languages. `ECHO` shows a line in the
terminal.

Before that line, the terminal shows the steps that turn your text into a
program. [How the compiler works](compiler.md) explains each of them.

Try leaving out the `;`. The program isn't run, and the terminal and the
**Problems** tab say what is missing and where. Click the message to jump to
that spot.

## 2. Remember something

```mythos
OLYMPUS |<|
  SONG hero = "Perseus";
  GOLD hp = 100;
  hp -= 30;
  ECHO(hero + " has " + hp + " hp");
|>|
```

A variable has a type, a name and maybe a first value. `SONG` is text and
`GOLD` is a whole number. There is also `SILVER` for decimals and `FATE` for
`BLESSED` (true) or `CURSED` (false).

While you type, the editor suggests words that fit. Press Tab or Enter to take
one.

## 3. Ask something

```mythos
OLYMPUS |<|
  SONG name;
  ECHO("Who goes there?");
  OFFER(name);
  ECHO("Welcome, " + name);
|>|
```

`OFFER` waits until you type an answer in the terminal and press Enter.

## 4. Decide

```mythos
OLYMPUS |<|
  GOLD age;
  ECHO("How old are you?");
  OFFER(age);
  TRIAL (age >= 18) |<|
    ECHO("You may enter the temple.");
  |>| VERDICT |<|
    ECHO("Come back in " + (18 - age) + " years.");
  |>|
|>|
```

`TRIAL` runs its block when the condition holds, and `VERDICT` when it doesn't.
Put a `RETRIAL (...)` between them to check something else first.

## 5. Repeat

```mythos
OLYMPUS |<|
  CHRONO (GOLD i PAST 1 FUTURE 5) |<|
    ECHO(i + " times 7 is " + i * 7);
  |>|

  GOLD power = 1;
  PROPHECY (power < 100) |<|
    power *= 2;
  |>|
  ECHO(power);
|>|
```

`CHRONO` counts from its `PAST` to its `FUTURE`, and both are included.
`PROPHECY` goes on for as long as its condition holds. If you make one that
never ends, press **Stop**.

## 6. Write a quest

```mythos
QUEST isPrime(GOLD n) REWARD FATE |<|
  TRIAL (n < 2) |<| BESTOW CURSED; |>|
  CHRONO (GOLD i PAST 2 FUTURE n - 1) |<|
    TRIAL (n % i == 0) |<| BESTOW CURSED; |>|
  |>|
  BESTOW BLESSED;
|>|

OLYMPUS |<|
  CHRONO (GOLD n PAST 1 FUTURE 20) |<|
    TRIAL (isPrime(n)) |<| ECHO(n); |>|
  |>|
|>|
```

A `QUEST` is a function, written before `OLYMPUS`. `REWARD` is the type it
gives back, and `BESTOW` gives it.

Type `isPrime(` and the editor shows what to fill in between the parentheses.

## 7. Keep many things

```mythos
CHEST Hero |<|
  SONG name;
  GOLD hp = 100;
|>|

OLYMPUS |<|
  Hero party[2];
  party[0].name = "Atalanta";
  party[1].name = "Achilles";
  party[1].hp -= 25;

  HERMES (Hero hero IN party) |<|
    ECHO(hero.name + ": " + hero.hp);
  |>|
|>|
```

An array holds many values of one type, counted from 0. A `CHEST` is a type of
your own, made of named fields. `HERMES` visits every item in turn.

## 8. Use what others wrote

```mythos
SUMMON "basics";

OLYMPUS |<|
  GOLD scores[] = {42, 7, 19};
  SORT(scores);
  ECHO("Lowest: " + scores[0]);
  ECHO("Average: " + SILVER(TOTAL(scores)) / MEASURE(scores));
|>|
```

`SUMMON` brings in another file. `basics` comes with Mythos, and has quests for
arrays, numbers and text.

`TOTAL` and `MEASURE` give `GOLD`, and `GOLD` divided by `GOLD` drops the
decimals. `SILVER(...)` turns the total into a `SILVER` first, to keep them.

## 9. Make a project

When a program grows, split it up. Press **+** in the list of files, name the
new file `party`, and put this in it:

```mythos
?? party.myth
CHEST Hero |<|
  SONG name = "Nobody";
  GOLD hp = 100;
|>|

QUEST show(Hero hero) |<|
  ECHO(hero.name + " has " + hero.hp + " hp");
|>|
```

Then use it from the first file:

```mythos
?? main.myth
SUMMON "party";

OLYMPUS |<|
  Hero hero;
  hero.name = "Penelope";
  show(hero);
|>|
```

When a file has a lot in it, give it a short name with
`SUMMON "party" AS p;`. Then you write `p.Hero` and `p.show(hero)`.

You can also start typing `show` or `Hero` in the first file and pick it from
the suggestions. The editor then writes the `SUMMON` for you.

**Run** works from both files. `party.myth` has no `OLYMPUS`, so then the
program that summons it starts.

## Where to go next

- Open **odyssey** from the Examples menu. It is a small game in three files
  that uses every part of Mythos, with comments.
- Open **calculator** to see how a variable, a `CHEST` and a quest can hold
  another quest.
- Look things up in the [language guide](language.md).
- Learn what [the editor](editor.md) can do.
- Open the **WebAssembly** tab after a run to see what your program became, and
  read [how the compiler works](compiler.md).
