"""
Lexer: turns Mythos source text into tokens.
"""
import re

from .ply import lex

from .errors import LEXICAL, MythError

reserved_words = {
    "AS": 'AS',
    'AND': 'AND_OP', # operator
    "BESTOW": 'BESTOW',
    "CHEST": 'CHEST',
    "CHOP": 'CHOP',
    "CHRONO": 'CHRONO',
    "DAY": 'DAY',
    "ECHO": 'ECHO',
    "FATE": 'FATE',
    "FUTURE": 'FUTURE',
    "GEMINI": 'GEMINI',
    "GOLD": 'GOLD',
    "HEAD": 'HEAD',
    "HERMES": 'HERMES',
    "HYDRA": 'HYDRA',
    "IN": 'IN',
    "NONE": 'NONE',
    "NOT": 'NOT_OP', # operator
    "OFFER": 'OFFER',
    "OLYMPUS": 'OLYMPUS',
    "OR": 'OR_OP', # operator
    "ORACLE": 'ORACLE',
    "PANDORA": 'PANDORA',
    "PAST": 'PAST',
    "PROPHECY": 'PROPHECY',
    "QUEST": 'QUEST',
    "RETRIAL": 'RETRIAL',
    "REWARD": 'REWARD',
    "SILVER": 'SILVER',
    "SKIP": 'SKIP',
    "SLAIN": 'SLAIN',
    "SONG": 'SONG',
    "STOP": 'STOP',
    "SUMMON": 'SUMMON',
    "TRIAL": 'TRIAL',
    "VERDICT": 'VERDICT'
}

RESERVED_WORDS_LIST = list(reserved_words.values())

ESCAPES = {'n': '\n', 't': '\t', '"': '"', '\\': '\\'}


class MythLexer:
    tokens = [
        'NUM',
        'TEXT',
        'ID',
        'BOOL',
    ]
    tokens.extend(RESERVED_WORDS_LIST)
    tokens.extend(
        [ # groupings
            'OPCOLUMN',
            'CLCOLUMN',
            'OPPAR',
            'CLPAR',
            'OPBRACK',
            'CLBRACK',
            'OPCURL',
            'CLCURL',
          # terminators and such dots
            'COLON',
            'SEMICOLON',
            'COMMA',
            'DOT',
          # operators
            'PLUS_OP',
            'MINUS_OP',
            'PRODUCT_OP',
            'DIV_OP',
            'MOD_OP',
            'POW_OP',
          # relation
            'GT_OP',
            'LT_OP',
            'GTE_OP',
            'LTE_OP',
            'NE_OP',
            'EQ_OP',
          # assign
            'ASSIGN',
            'ADD_ASSIGN',
            'SUB_ASSIGN',
            'MUL_ASSIGN',
            'DIV_ASSIGN',
            'MOD_ASSIGN',
            'POW_ASSIGN',
        ]
    )


    # \r is ignored so files saved with Windows line endings work too
    t_ignore = ' \t\r'

    def t_newline(self, t):
        r'\n+'
        t.lexer.lineno += len(t.value)

    def t_COMMENT(self, t):
        r'\?\?.*'
        # Only the formatter wants these, so they don't go to the parser
        t.char_line = self.find_column(t)
        self.COMMENT_LIST.append(t)

    def t_BLOCK_COMMENT(self, t):
        r'\?\*[\s\S]*?\*\?'
        t.type = 'COMMENT'
        t.char_line = self.find_column(t)
        t.lexer.lineno += t.value.count('\n')
        self.COMMENT_LIST.append(t)

    def t_OPEN_COMMENT(self, t):
        r'\?\*[\s\S]*'
        self.ERROR_LIST.append(MythError(
            'This comment never ends. Close it with *?', LEXICAL, t.lineno, self.find_column(t)))

    def t_OPCOLUMN(self, t):
        r'\|\<\|'
        t.type = 'OPCOLUMN'
        t.char_line = self.find_column(t)
        t.description = 'open-column'
        return t

    def t_CLCOLUMN(self, t):
        r'\|\>\|'
        t.type = 'CLCOLUMN'
        t.char_line = self.find_column(t)
        t.description = 'close-column'
        return t

    def t_OPPAR(self, t):
        r'\('
        t.type = 'OPPAR'
        t.char_line = self.find_column(t)
        t.description = 'open-parenthesis'
        return t

    def t_CLPAR(self, t):
        r'\)'
        t.type = 'CLPAR'
        t.char_line = self.find_column(t)
        t.description = 'close-parenthesis'
        return t

    def t_OPBRACK(self, t):
        r'\['
        t.type = 'OPBRACK'
        t.char_line = self.find_column(t)
        t.description = 'open-brack'
        return t

    def t_CLBRACK(self, t):
        r'\]'
        t.type = 'CLBRACK'
        t.char_line = self.find_column(t)
        t.description = 'close-brack'
        return t

    def t_OPCURL(self, t):
        r'\{'
        t.type = 'OPCURL'
        t.char_line = self.find_column(t)
        t.description = 'open-curl'
        return t

    def t_CLCURL(self, t):
        r'\}'
        t.type = 'CLCURL'
        t.char_line = self.find_column(t)
        t.description = 'close-curl'
        return t

    def t_COLON(self, t):
        r'\:'
        t.type = 'COLON'
        t.char_line = self.find_column(t)
        t.description = 'colon'
        return t

    def t_COMMA(self ,t):
        r'\,'
        t.type = 'COMMA'
        t.char_line = self.find_column(t)
        t.description = 'comma'
        return t

    def t_SEMICOLON(self, t):
        r'\;'
        t.type = 'SEMICOLON'
        t.char_line = self.find_column(t)
        t.description = 'semicolon'
        return t

    def t_DOT(self, t):
        r'\.'
        t.type = 'DOT'
        t.char_line = self.find_column(t)
        t.description = 'dot'
        return t

    def t_ADD_ASSIGN(self, t):
        r'\+\='
        t.type = 'ADD_ASSIGN'
        t.char_line = self.find_column(t)
        t.description = 'add-assign'
        return t

    def t_SUB_ASSIGN(self, t):
        r'\-\='
        t.type = 'SUB_ASSIGN'
        t.char_line = self.find_column(t)
        t.description = 'sub-assign'
        return  t

    def t_MUL_ASSIGN(self, t):
        r'\*\='
        t.type = 'MUL_ASSIGN'
        t.char_line = self.find_column(t)
        t.description = 'mul-assign'
        return t

    def t_DIV_ASSIGN(self, t):
        r'\/\='
        t.type = 'DIV_ASSIGN'
        t.char_line = self.find_column(t)
        t.description = 'div-assign'
        return t

    def t_MOD_ASSIGN(self, t):
        r'\%\='
        t.type = 'MOD_ASSIGN'
        t.char_line = self.find_column(t)
        t.description = 'mod-assign'
        return t

    def t_POW_ASSIGN(self, t):
        r'\^\='
        t.type = 'POW_ASSIGN'
        t.char_line = self.find_column(t)
        t.description = 'pow-assign'
        return t

    def t_PLUS_OP(self, t):
        r'\+'
        t.type = 'PLUS_OP'
        t.char_line = self.find_column(t)
        t.description = 'plus-operator'
        return t

    def t_MINUS_OP(self, t):
        r'\-'
        t.type = 'MINUS_OP'
        t.char_line = self.find_column(t)
        t.description = 'minus-operator'
        return t

    def t_PRODUCT_OP(self, t):
        r'\*'
        t.type = 'PRODUCT_OP'
        t.char_line = self.find_column(t)
        t.description = 'product-operator'
        return t

    def t_DIV_OP(self, t):
        r'\/'
        t.type = 'DIV_OP'
        t.char_line = self.find_column(t)
        t.description = 'div-operator'
        return t

    def t_MOD_OP(self, t):
        r'\%'
        t.type = 'MOD_OP'
        t.char_line = self.find_column(t)
        t.description = 'mod-operator'
        return t

    def t_POW_OP(self, t):
        r'\^'
        t.type = 'POW_OP'
        t.char_line = self.find_column(t)
        t.description = 'pow-operator'
        return t

    def t_GTE_OP(self, t):
        r'\>\='
        t.type = 'GTE_OP'
        t.char_line = self.find_column(t)
        t.description = 'gte-operator'
        return t

    def t_LTE_OP(self, t):
        r'\<\='
        t.type = 'LTE_OP'
        t.char_line = self.find_column(t)
        t.description = 'lte-operator'
        return t

    def t_NE_OP(self, t):
        r'\!\='
        t.type = 'NE_OP'
        t.char_line = self.find_column(t)
        t.description ='ne-operator'
        return t

    def t_EQ_OP(self, t):
        r'\=\='
        t.type = 'EQ_OP'
        t.char_line = self.find_column(t)
        t.description = 'eq-operator'
        return t

    def t_GT_OP(self, t):
        r'\>'
        t.type = 'GT_OP'
        t.char_line = self.find_column(t)
        t.description = 'gt-operator'
        return t

    def t_LT_OP(self, t):
        r'\<'
        t.type = 'LT_OP'
        t.char_line = self.find_column(t)
        t.description = 'lt-operator'
        return t

    def t_ASSIGN(self, t):
        r'\='
        t.type = 'ASSIGN'
        t.char_line = self.find_column(t)
        t.description = 'assign'
        return t

    def t_BAD_NAME(self, t):
        r'\d+(\.\d+)?[_a-zA-Z][_a-zA-Z0-9]*'
        self.append_error(f"{t.value!r} is not a number, and names can't start with a digit",
            line=t.lineno, char_line=self.find_column(t))

    def t_NUM(self, t):
        r'\d+(\.\d+)?'
        t.type = 'NUM'
        t.char_line = self.find_column(t)
        t.description = 'num-literal'
        return t

    def t_TEXT(self, t):
        r'\"(?:[^\n\r\\]|\\.)*?\"'
        t.type = 'TEXT'
        t.char_line = self.find_column(t)
        t.description = 'text-literal'
        for escape in re.finditer(r'\\(.)', t.value):
            if escape[1] not in ESCAPES:
                self.append_error(
                    f"Unknown escape '{escape[0]}'. Use \\n, \\t, \\\" or \\\\",
                    line=t.lineno, char_line=t.char_line + escape.start())
        return t

    def t_OPEN_TEXT(self, t):
        r'\"[^\n\r]*'
        self.append_error('Text is missing its closing quotation mark (")',
            line=t.lineno, char_line=self.find_column(t))

    def t_ID(self, t):
        r'[_a-zA-Z][_a-zA-Z0-9]*'
        t.type = reserved_words.get(t.value, 'ID')
        t.char_line = self.find_column(t)
        if t.value in ['BLESSED', 'CURSED']:
            t.type = 'BOOL'
        if t.type == 'ID': t.description = 'identifier'
        else: t.description = 'reserved word'
        return t

    def t_error(self, t):
        self.append_error(f"Character not found {t.value[0]!r}",
            line=t.lexer.lineno, char_line=self.find_column(t))
        t.lexer.skip(1)

    def __init__(self):
        self.lexer = lex.lex(module=self)
        self.input('')

    def find_column(self, token):
        line_start = self.data.rfind('\n', 0, token.lexpos) + 1
        return (token.lexpos - line_start) + 1

    def append_error(self, message, line=0, char_line=0):
        self.ERROR_LIST.append(MythError(message, LEXICAL, line, char_line))

    def input(self, data=''):
        """Read all of ``data``, filling the three lists."""
        self.data = data
        self.COMMENT_LIST = []
        self.ERROR_LIST = []
        self.TOKEN_LIST = []
        self.lexer.lineno = 1
        self.lexer.input(data)
        self.TOKEN_LIST.extend(iter(self.lexer.token, None))
