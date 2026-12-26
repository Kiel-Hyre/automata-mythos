"""
Formatter: writes a program again with tidy spacing and indentation.

It works on tokens instead of the syntax tree, because the tree has no
comments. It never adds, removes or changes a token, only the space between
them.
"""
INDENT = '  '

# Followed by a space when a parenthesis comes next: TRIAL (x), but ECHO(x)
SPACED = {'TRIAL', 'RETRIAL', 'HYDRA', 'HEAD', 'CHRONO', 'HERMES', 'PROPHECY'}
OPENERS = {'OPPAR', 'OPBRACK', 'OPCURL'}
CLOSERS = {'CLPAR', 'CLBRACK', 'CLCURL'}
VALUE_ENDS = {'ID', 'NUM', 'TEXT', 'BOOL', 'NONE', 'CLPAR', 'CLBRACK'}
CALLABLE = {'ID', 'ECHO', 'OFFER', 'GOLD', 'SILVER', 'SONG', 'FATE', 'GEMINI', 'ORACLE', 'QUEST'}


def is_sign(token, before):
    """Is this - for a negative number, and not for subtracting?"""
    return token.type == 'MINUS_OP' and (before is None or before.type not in VALUE_ENDS)


class Formatter:

    def __init__(self, tokens, comments):
        self.items = sorted(tokens + comments, key=lambda token: token.lexpos)
        self.lines = []
        self.line = ''
        self.blocks = []  # the first word of every open block
        self.first = None  # the first token of this statement
        self.brackets = 0
        self.last = None  # the token before this one, comments don't count
        self.last_sign = False  # was that a - that belongs to a number?
        self.before_last = None
        self.gives = 0  # how many < of QUEST<GOLD> or QUEST show<T> are open
        self.last_gives = False  # was that a < or > of those?
        self.after_comment = False
        self.is_glued = False  # is there a comment right before, in this statement?
        self.last_line = 1  # where the previous item was in the source

    def format(self):
        for i, item in enumerate(self.items):
            following = next(
                (t for t in self.items[i + 1:] if t.type != 'COMMENT'), None)
            if item.type != 'COMMENT':
                self.token(item)
            elif self.line and following and '\n' not in item.value \
                    and item.lineno == self.last_line == following.lineno:
                # In the middle of a statement: GOLD hp = 5 ?* of 10 *? + more;
                self.line += ('' if self.last.type in OPENERS else ' ') + item.value
                self.is_glued = True
                continue
            else:
                self.comment(item, following)
            self.is_glued = False
            self.after_comment = item.type == 'COMMENT'
            self.last_line = item.lineno + item.value.count('\n')
        self.end_line()
        return '\n'.join(self.lines).strip('\n') + '\n' if self.items else ''

    # Lines

    def end_line(self):
        if self.line:
            self.lines.append(self.line.rstrip())
        self.line = ''

    def start_line(self, token, following=None):
        """Begin a line, with the indentation that fits this token."""
        depth = sum(2 if word == 'HYDRA' else 1 for word in self.blocks)
        if self.first is None:
            # HEAD and SLAIN stand one step outside the statements they hold
            if (following or token).type in ('HEAD', 'SLAIN'):
                depth -= 1
        elif self.brackets:
            depth += self.brackets - (token.type in CLOSERS)
        else:
            depth += 1
        self.line = INDENT * depth

    def keep_blank_line(self, item):
        """Keep one empty line where the writer left some, but not after |<|."""
        opened = self.last and self.last.type in ('OPCOLUMN', 'COLON') and not self.after_comment
        if item.lineno > self.last_line + 1 and self.lines and not opened:
            self.lines.append('')

    # Items

    def comment(self, item, following):
        text = item.value.rstrip()
        if text.startswith('??') and text[2:3].isalnum():
            text = '?? ' + text[2:]
        if '\n' in text:
            self.end_line()
            self.keep_blank_line(item)
            self.start_line(item, following)
            # The other lines move along with the first one
            moved = len(self.line) - (item.char_line - 1)
            first, *others = text.split('\n')
            others = [' ' * max(0, len(line) - len(line.lstrip()) + moved) + line.strip() for line in others]
            self.line += '\n'.join([first.rstrip(), *(line.rstrip() for line in others)])
        elif self.last is not None and item.lineno == self.last_line:
            # Next to code, so it goes at the end of that line
            if self.line:
                self.line += '  ' + text
            else:
                self.lines[-1] += '  ' + text
        else:
            self.end_line()
            self.keep_blank_line(item)
            self.start_line(item, following)
            self.line += text
        self.end_line()

    def token(self, token):
        kind, last = token.type, self.last
        sign = is_sign(token, last)
        opens = kind == 'LT_OP' and (last.type == 'QUEST' or (
            last.type == 'ID' and self.before_last and self.before_last.type == 'QUEST'))
        closes = kind == 'GT_OP' and self.gives > 0
        if kind == 'CLCOLUMN':
            self.close_block(token)
        elif self.first is None:
            # These go behind the line that was just finished
            if last and last.type == 'CLCOLUMN' and kind in ('RETRIAL', 'VERDICT') \
                    and not self.after_comment:
                self.line = self.lines.pop() + ' '
            elif last and last.type in ('CLCOLUMN', 'SEMICOLON') and kind == 'SEMICOLON' \
                    and not self.after_comment:
                self.line = self.lines.pop()
            else:
                self.keep_blank_line(token)
                self.separate(token)
                self.start_line(token)
            self.line += token.value
        elif not self.line or (
                token.lineno > self.last_line and kind not in ('SEMICOLON', 'OPCOLUMN')):
            # The writer broke this statement here, so keep it that way
            self.end_line()
            self.start_line(token)
            self.line += token.value
        else:
            space = '' if opens or closes else self.space(token)
            if self.is_glued and kind not in CLOSERS and kind not in ('SEMICOLON', 'COMMA'):
                space = ' '
            self.line += space + token.value

        if self.first is None:
            self.first = token
        self.brackets += (kind in OPENERS) - (kind in CLOSERS)
        self.gives += opens - closes
        self.before_last = last
        self.last, self.last_sign, self.last_gives = token, sign, opens or closes

        if kind == 'OPCOLUMN':
            self.blocks.append(self.first.type)
        # The only colons are the ones after HEAD (...) and SLAIN
        if kind in ('OPCOLUMN', 'CLCOLUMN', 'SEMICOLON', 'COLON'):
            self.first = None
            self.end_line()

    def close_block(self, token):
        self.blocks.pop()
        if self.last.type == 'OPCOLUMN' and not self.after_comment:
            self.line = self.lines.pop() + ' '
        else:
            self.start_line(token)
        self.line += token.value

    def separate(self, token):
        """An empty line after every block at the top of the program."""
        if not self.blocks and self.last is not None and self.last.type == 'CLCOLUMN':
            comments = 0
            while self.lines[-1 - comments].startswith(('??', '?*')):
                comments += 1
            place = len(self.lines) - comments
            if self.lines[place - 1]:
                self.lines.insert(place, '')

    def space(self, token):
        kind, last = token.type, self.last
        if kind in ('SEMICOLON', 'COMMA', 'DOT', 'COLON') or kind in CLOSERS:
            return ''
        if last.type in OPENERS or last.type == 'DOT' or self.last_sign:
            return ''
        if self.last_gives and (last.type == 'LT_OP' or kind == 'OPPAR'):
            return ''
        if kind == 'OPPAR':
            return '' if last.type in CALLABLE else ' '
        if kind == 'OPBRACK':
            return ''
        return ' '


def format_tokens(tokens, comments):
    return Formatter(tokens, comments).format()
