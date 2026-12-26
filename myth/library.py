"""
The files every program can SUMMON without having them. They are written in
Mythos, in the folder library/. One in a folder in there has a dot in its name:
library/std/files.myth is "std.files".

A QUEST without a block, like ``QUEST read(SONG path) REWARD SONG;``, is something
that Mythos can't say itself. Some are instructions of WebAssembly, see the end
of runtime.py. The others are done by the computer that runs the program, see
host.py. One without a ?? comment is only for the other QUESTs in its file.
"""
import re
from pathlib import Path

FOLDER = Path(__file__).with_name('library')
LIBRARY = {
    '.'.join(path.relative_to(FOLDER).with_suffix('').parts): path.read_text(encoding='utf-8')
    for path in sorted(FOLDER.rglob('*.myth'))}

# Part of basics.myth, but built into the compiler because they work on more
# than one type: name -> (how many values, what they can be)
BASICS = 'basics'
NATIVE = {
    'MEASURE': (1, 'a SONG or an array'),
    'LEAST': (2, 'GOLD or SILVER'),
    'GREATEST': (2, 'GOLD or SILVER'),
    'ABSOLUTE': (1, 'GOLD or SILVER'),
}


def quests(in_folder):
    return {quest: file for file, source in LIBRARY.items() if ('.' in file) == in_folder
        for quest in re.findall(r'^\?\?.*\nQUEST (\w+)', source, re.MULTILINE)}


# Where each QUEST of the library is, for telling people what to SUMMON
QUESTS = {**quests(in_folder=False), **dict.fromkeys(NATIVE, BASICS)}
FOLDER_QUESTS = quests(in_folder=True)
