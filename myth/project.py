"""
The other files of a program, for SUMMON.
"""
from collections.abc import Mapping


class Folder(Mapping):
    """The text of every .myth file in a folder, by the name that SUMMON uses:
    "heroes", and "monsters.sea" for one in a folder inside of it. Files are only
    read when something asks for them."""

    def __init__(self, folder, without=None):
        self.folder, self.without = folder, without

    def __getitem__(self, name):
        path = self.folder.joinpath(*name.split('.')).with_suffix('.myth')
        try:
            return path.read_text(encoding='utf-8', errors='replace')
        except (OSError, ValueError):
            raise KeyError(name) from None

    def __iter__(self):
        for pattern in ('*.myth', '*/*.myth'):
            for path in sorted(self.folder.glob(pattern)):
                if path != self.without:
                    yield '.'.join(path.relative_to(self.folder).with_suffix('').parts)

    def __len__(self):
        return sum(1 for _ in self)
