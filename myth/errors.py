"""
The one error type every compiler phase reports.
"""

LEXICAL = 'lexical'
SYNTAX = 'syntax'
SEMANTIC = 'semantic'
WARNING = 'warning'  # from the linter, the program still runs


def path_of(file):
    """monsters.sea is the file monsters/sea.myth"""
    return file.replace('.', '/') + '.myth'


class MythError(Exception):
    """A mistake in the user's program, at a 1-based line and column."""

    def __init__(self, message, code, line=0, char_line=0, file=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.line = line
        self.char_line = char_line
        self.file = file  # the name of the file it is in, without .myth

    def __repr__(self):
        return f'{self.line}:{self.char_line} {self.code}: {self.message}'
