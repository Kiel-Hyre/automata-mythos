"""
The files every program can SUMMON without having them. They are in library/
at the top of the project, and written in Mythos.
"""
import re
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[5] / 'library'
LIBRARY = {
    path.stem: path.read_text(encoding='utf-8') for path in sorted(FOLDER.glob('*.myth'))}

# Part of basics.myth, but built into the compiler because they work on more
# than one type: name -> (how many values, what they can be)
BASICS = 'basics'
NATIVE = {
    'MEASURE': (1, 'a SONG or an array'),
    'LEAST': (2, 'GOLD or SILVER'),
    'GREATEST': (2, 'GOLD or SILVER'),
    'ABSOLUTE': (1, 'GOLD or SILVER'),
}

# Where each QUEST of the library is, for telling people what to SUMMON
QUESTS = {
    **{quest: file for file, source in LIBRARY.items()
        for quest in re.findall(r'^QUEST (\w+)', source, re.MULTILINE)},
    **dict.fromkeys(NATIVE, BASICS),
}
