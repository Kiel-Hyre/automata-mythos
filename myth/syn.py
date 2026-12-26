"""
Parser: turns tokens into a syntax tree (see nodes.py).

Every ``p_`` method holds one grammar rule in its docstring. PLY reads those
docstrings and builds the LALR(1) parsing table from them.
"""
import re
from collections import deque

from .ply import yacc

from . import nodes as n
from .errors import SYNTAX, MythError
from .library import LIBRARY
from .lex import ESCAPES, RESERVED_WORDS_LIST, MythLexer

# Punctuation the parser can add by itself to keep going after an error, so
# one forgotten semicolon doesn't hide the mistakes that come after it.
REPAIRS = {
    'SEMICOLON': ';',
    'CLPAR': ')',
    'CLBRACK': ']',
    'CLCURL': '}',
    'COLON': ':',
}

TIPS = {
    'RETRIAL': 'RETRIAL must come right after a TRIAL or RETRIAL block',
    'VERDICT': 'VERDICT must come right after a TRIAL or RETRIAL block',
    'HEAD': 'HEAD can only be used inside a HYDRA block, before SLAIN',
    'SLAIN': 'SLAIN can only be used once, at the end of a HYDRA block',
    'QUEST': 'A QUEST must be written before OLYMPUS, outside any other block',
    'CHEST': 'A CHEST must be written before OLYMPUS, outside any other block',
    'SUMMON': 'SUMMON must be written before OLYMPUS, outside any other block',
}


class MythSyntax:
    tokens = MythLexer.tokens
    start = 'program'

    # Loosest first. A line lower down binds tighter.
    precedence = (
        ('left', 'OR_OP'),
        ('left', 'AND_OP'),
        ('right', 'NOT_OP'),
        ('left', 'EQ_OP', 'NE_OP', 'GT_OP', 'GTE_OP', 'LT_OP', 'LTE_OP'),
        ('left', 'PLUS_OP', 'MINUS_OP'),
        ('left', 'PRODUCT_OP', 'DIV_OP', 'MOD_OP'),
        ('right', 'UMINUS'),
        ('right', 'POW_OP'),
    )

    # Program

    def p_program(self, p):
        '''program : globals OLYMPUS block
                   | globals'''
        groups = {n.Summon: [], n.Chest: [], n.Quest: [], n.Var: []}
        for item in p[1]:
            groups[type(item)].append(item)
        place, body = (self.at(p, 2), p[3]) if len(p) == 4 else ((1, 1), None)
        p[0] = n.Program(*place, *groups.values(), body)

    def p_globals(self, p):
        '''globals : globals global
                   | empty'''
        p[0] = p[1] + p[2] if len(p) == 3 else []

    def p_global(self, p):
        '''global : chest
                  | quest'''
        p[0] = [p[1]]

    def p_global_vars(self, p):
        '''global : declaration
                  | pandora'''
        p[0] = p[1].vars

    def p_global_summon(self, p):
        '''global : SUMMON TEXT SEMICOLON'''
        name = file_name(p[2])
        # One from a folder keeps its whole name, so you can see where it is from
        p[0] = [n.Summon(*self.at(p, 2), name, name if '.' in name else None)]

    def p_global_summon_as(self, p):
        '''global : SUMMON TEXT AS ID SEMICOLON'''
        p[0] = [n.Summon(*self.at(p, 2), file_name(p[2]), p[4])]

    def p_global_empty(self, p):
        '''global : SEMICOLON'''
        p[0] = []

    def p_block(self, p):
        '''block : OPCOLUMN statements CLCOLUMN'''
        p[0] = p[2]

    # CHEST and QUEST

    def p_chest(self, p):
        '''chest : CHEST ID OPCOLUMN members CLCOLUMN'''
        p[0] = n.Chest(*self.at(p, 2), p[2], p[4])

    def p_members(self, p):
        '''members : members declaration
                   | members pandora
                   | members SEMICOLON
                   | empty'''
        p[0] = p[1] or []
        if len(p) == 3 and p[2] != ';':
            p[0] = p[0] + p[2].vars

    def p_quest(self, p):
        '''quest : QUEST ID OPPAR parameters CLPAR reward block
                 | QUEST ID LT_OP generics GT_OP OPPAR parameters CLPAR reward block
                 | QUEST ID OPPAR parameters CLPAR reward SEMICOLON'''
        generics = p[4] if len(p) == 11 else []
        *_, parameters, _, reward, block = p[1:]
        p[0] = n.Quest(*self.at(p, 2), p[2], parameters, *reward,
            None if block == ';' else block, generics)

    def p_generics(self, p):
        '''generics : generics COMMA ID
                    | ID'''
        name = len(p) - 1
        p[0] = (p[1] if name == 3 else []) + [n.TypeName(*self.at(p, name), p[name])]

    def p_parameters(self, p):
        '''parameters : parameterList
                      | empty'''
        p[0] = p[1] or []

    def p_parameterList(self, p):
        '''parameterList : parameterList COMMA parameter
                         | parameter'''
        p[0] = p[1] + [p[3]] if len(p) == 4 else [p[1]]

    def p_parameter(self, p):
        '''parameter : dataType ID emptyDims'''
        p[0] = n.Param(*self.at(p, 2), p[1], p[2], p[3])

    def p_parameter_quest(self, p):
        '''parameter : QUEST ID OPPAR parameters CLPAR
                     | QUEST gives ID OPPAR parameters CLPAR'''
        name = len(p) - 4
        shape = n.QuestShape(*self.at(p, 1), p[name + 2], *(p[2] if name == 3 else (None, 0)))
        p[0] = n.Param(*self.at(p, name), shape, p[name], 0)

    def p_emptyDims(self, p):
        '''emptyDims : emptyDims OPBRACK CLBRACK
                     | empty'''
        p[0] = p[1] + 1 if len(p) == 4 else 0

    def p_reward(self, p):
        '''reward : REWARD given
                  | empty'''
        p[0] = p[2] if len(p) == 3 else (None, 0)

    def p_gives(self, p):
        '''gives : LT_OP given GT_OP'''
        p[0] = p[2]

    def p_given(self, p):
        '''given : dataType emptyDims'''
        p[0] = p[1], p[2]

    def p_given_quest(self, p):
        '''given : QUEST OPPAR parameters CLPAR
                 | QUEST gives OPPAR parameters CLPAR'''
        gives = p[2] if len(p) == 6 else (None, 0)
        p[0] = n.QuestShape(*self.at(p, 1), p[len(p) - 2], *gives), 0

    # Declarations

    def p_dataType(self, p):
        '''dataType : SONG
                    | GOLD
                    | SILVER
                    | FATE
                    | ID'''
        p[0] = n.TypeName(*self.at(p, 1), p[1])

    def p_pandora(self, p):
        '''pandora : PANDORA declaration'''
        for var in p[2].vars:
            var.constant = True
        p[0] = p[2]

    def p_declaration(self, p):
        '''declaration : dataType variables SEMICOLON'''
        for var in p[2]:
            var.type_name = p[1]
        p[0] = n.Declare(p[1].line, p[1].char_line, p[2])

    def p_declaration_quest(self, p):
        '''declaration : QUEST variables SEMICOLON
                       | QUEST gives variables SEMICOLON'''
        variables = p[len(p) - 2]
        for var in variables:
            var.type_name = n.QuestShape(*self.at(p, 1), None, *(p[2] if len(p) == 5 else (None, 0)))
        p[0] = n.Declare(*self.at(p, 1), variables)

    def p_variables(self, p):
        '''variables : variables COMMA variable
                     | variable'''
        p[0] = p[1] + [p[3]] if len(p) == 4 else [p[1]]

    def p_variable(self, p):
        '''variable : ID
                    | ID ASSIGN expression'''
        p[0] = n.Var(*self.at(p, 1), p[1], [], p[3] if len(p) == 4 else None)

    def p_variable_array(self, p):
        '''variable : ID dims
                    | ID dims ASSIGN arrayLiteral'''
        p[0] = n.Var(*self.at(p, 1), p[1], p[2], p[4] if len(p) == 5 else None)

    def p_variable_array_auto(self, p):
        '''variable : ID OPBRACK CLBRACK ASSIGN arrayLiteral
                    | ID OPBRACK CLBRACK dims ASSIGN arrayLiteral
                    | ID OPBRACK CLBRACK ASSIGN expression
                    | ID OPBRACK CLBRACK brackets ASSIGN expression'''
        p[0] = n.Var(*self.at(p, 1), p[1],
            [None] + (p[4] if len(p) == 7 else []), p[len(p) - 1])

    def p_brackets(self, p):
        '''brackets : brackets OPBRACK CLBRACK
                    | OPBRACK CLBRACK'''
        p[0] = p[1] + [None] if len(p) == 4 else [None]

    def p_dims(self, p):
        '''dims : dims OPBRACK expression CLBRACK
                | OPBRACK expression CLBRACK'''
        p[0] = p[1] + [p[3]] if len(p) == 5 else [p[2]]

    def p_arrayLiteral(self, p):
        '''arrayLiteral : OPCURL arrayItems CLCURL
                        | OPCURL CLCURL'''
        p[0] = n.ArrayLit(*self.at(p, 1), p[2] if len(p) == 4 else [])

    def p_arrayItems(self, p):
        '''arrayItems : arrayItems COMMA arrayItem
                      | arrayItem'''
        p[0] = p[1] + [p[3]] if len(p) == 4 else [p[1]]

    def p_arrayItem(self, p):
        '''arrayItem : expression
                     | arrayLiteral'''
        p[0] = p[1]

    # Statements

    def p_statements(self, p):
        '''statements : statements statement
                      | empty'''
        p[0] = p[1] or []
        if len(p) == 3 and p[2] is not None:
            p[0].append(p[2])

    def p_statement(self, p):
        '''statement : declaration
                     | pandora
                     | trial
                     | hydra
                     | chrono
                     | hermes
                     | prophecy'''
        p[0] = p[1]

    def p_statement_empty(self, p):
        '''statement : SEMICOLON'''
        p[0] = None

    def p_statement_expression(self, p):
        '''statement : expression SEMICOLON'''
        p[0] = n.ExprStatement(p[1].line, p[1].char_line, p[1])

    def p_statement_assign(self, p):
        '''statement : place assignOP expression SEMICOLON'''
        p[0] = n.Assign(*p[2][1], p[1], p[2][0], p[3])

    def p_assignOP(self, p):
        '''assignOP : ASSIGN
                    | ADD_ASSIGN
                    | SUB_ASSIGN
                    | MUL_ASSIGN
                    | DIV_ASSIGN
                    | MOD_ASSIGN
                    | POW_ASSIGN'''
        p[0] = (p[1][:-1] or None, self.at(p, 1))

    def p_statement_offer(self, p):
        '''statement : OFFER OPPAR place CLPAR SEMICOLON'''
        p[0] = n.Offer(*self.at(p, 1), p[3])

    def p_statement_echo(self, p):
        '''statement : ECHO OPPAR expression CLPAR SEMICOLON
                     | ECHO OPPAR CLPAR SEMICOLON'''
        p[0] = n.Echo(*self.at(p, 1), p[3] if len(p) == 6 else None)

    def p_statement_jump(self, p):
        '''statement : STOP SEMICOLON
                     | SKIP SEMICOLON
                     | CHOP SEMICOLON'''
        p[0] = n.Jump(*self.at(p, 1), p[1])

    def p_statement_bestow(self, p):
        '''statement : BESTOW expression SEMICOLON
                     | BESTOW SEMICOLON'''
        p[0] = n.Bestow(*self.at(p, 1), p[2] if len(p) == 4 else None)

    def p_trial(self, p):
        '''trial : TRIAL OPPAR expression CLPAR block retrials verdict'''
        p[0] = n.Trial(*self.at(p, 1), [(p[3], p[5])] + p[6], p[7])

    def p_retrials(self, p):
        '''retrials : retrials RETRIAL OPPAR expression CLPAR block
                    | empty'''
        p[0] = p[1] + [(p[4], p[6])] if len(p) == 7 else []

    def p_verdict(self, p):
        '''verdict : VERDICT block
                   | empty'''
        p[0] = p[2] if len(p) == 3 else None

    def p_hydra(self, p):
        '''hydra : HYDRA OPPAR expression CLPAR OPCOLUMN semicolons heads slain CLCOLUMN'''
        p[0] = n.Hydra(*self.at(p, 1), p[3], p[7], p[8])

    def p_semicolons(self, p):
        '''semicolons : semicolons SEMICOLON
                      | empty'''

    def p_heads(self, p):
        '''heads : heads HEAD OPPAR expression CLPAR COLON statements
                 | empty'''
        p[0] = []
        if len(p) == 8:
            p[0] = p[1] + [n.Head(*self.at(p, 2), p[4], p[7])]

    def p_slain(self, p):
        '''slain : SLAIN COLON statements
                 | empty'''
        p[0] = p[3] if len(p) == 4 else None

    def p_chrono(self, p):
        '''chrono : CHRONO OPPAR loopTarget PAST expression FUTURE expression day CLPAR block'''
        p[0] = n.Chrono(*self.at(p, 1), p[3], p[5], p[7], p[8], p[10])

    def p_day(self, p):
        '''day : DAY expression
               | empty'''
        p[0] = p[2] if len(p) == 3 else None

    def p_hermes(self, p):
        '''hermes : HERMES OPPAR loopTarget IN expression CLPAR block'''
        p[0] = n.Hermes(*self.at(p, 1), p[3], p[5], p[7])

    def p_loopTarget_new(self, p):
        '''loopTarget : dataType ID'''
        p[0] = n.Var(*self.at(p, 2), p[2], [], None, p[1])

    def p_loopTarget_place(self, p):
        '''loopTarget : place'''
        p[0] = p[1]

    def p_prophecy(self, p):
        '''prophecy : PROPHECY OPPAR expression CLPAR block'''
        p[0] = n.Prophecy(*self.at(p, 1), p[3], p[5])

    # Expressions

    def p_expression_binary(self, p):
        '''expression : expression PLUS_OP expression
                      | expression MINUS_OP expression
                      | expression PRODUCT_OP expression
                      | expression DIV_OP expression
                      | expression MOD_OP expression
                      | expression POW_OP expression
                      | expression EQ_OP expression
                      | expression NE_OP expression
                      | expression GT_OP expression
                      | expression GTE_OP expression
                      | expression LT_OP expression
                      | expression LTE_OP expression
                      | expression AND_OP expression
                      | expression OR_OP expression'''
        p[0] = n.Binary(*self.at(p, 2), p[2], p[1], p[3])

    def p_expression_unary(self, p):
        '''expression : NOT_OP expression
                      | MINUS_OP expression %prec UMINUS'''
        p[0] = n.Unary(*self.at(p, 1), p[1], p[2])

    def p_expression_group(self, p):
        '''expression : OPPAR expression CLPAR'''
        p[0] = p[2]

    def p_expression_place(self, p):
        '''expression : place'''
        p[0] = p[1]

    def p_expression_num(self, p):
        '''expression : NUM'''
        p[0] = n.Num(*self.at(p, 1), p[1])

    def p_expression_text(self, p):
        '''expression : TEXT'''
        p[0] = n.Text(*self.at(p, 1), unescape(p[1]))

    def p_expression_bool(self, p):
        '''expression : BOOL'''
        p[0] = n.Bool(*self.at(p, 1), p[1] == 'BLESSED')

    def p_expression_none(self, p):
        '''expression : NONE'''
        p[0] = n.Nothing(*self.at(p, 1))

    def p_place_name(self, p):
        '''place : ID'''
        p[0] = n.Name(*self.at(p, 1), p[1])

    def p_place_call(self, p):
        '''place : ID OPPAR arguments CLPAR
                 | ID OPPAR CLPAR'''
        p[0] = n.Call(*self.at(p, 1), p[1], p[3] if len(p) == 5 else [])

    def p_place_call_field(self, p):
        '''place : place DOT ID OPPAR arguments CLPAR
                 | place DOT ID OPPAR CLPAR'''
        p[0] = n.Call(*self.at(p, 3), p[3], p[5] if len(p) == 7 else [],
            n.Field(*self.at(p, 3), p[1], p[3]))

    def p_place_convert(self, p):
        '''place : GOLD OPPAR expression CLPAR
                 | SILVER OPPAR expression CLPAR
                 | SONG OPPAR expression CLPAR
                 | FATE OPPAR expression CLPAR
                 | GEMINI OPPAR expression CLPAR
                 | ORACLE OPPAR expression CLPAR'''
        p[0] = n.Call(*self.at(p, 1), p[1], [p[3]])

    def p_place_index(self, p):
        '''place : place OPBRACK expression CLBRACK'''
        p[0] = n.Index(*self.at(p, 2), p[1], p[3])

    def p_place_field(self, p):
        '''place : place DOT ID'''
        p[0] = n.Field(*self.at(p, 3), p[1], p[3])

    def p_arguments(self, p):
        '''arguments : arguments COMMA expression
                     | expression'''
        p[0] = p[1] + [p[3]] if len(p) == 4 else [p[1]]

    def p_empty(self, p):
        'empty :'

    # Errors

    def p_error(self, token):
        """Report the unexpected token, then add what was missing or give up."""
        wanted = {t for t in [*self.tokens, '$end'] if self.accepts(t)}
        last = self.last_token
        last = getattr(last, 'after', last)
        line = last.lineno if last else 1
        char_line = last.char_line + len(last.value) if last else 1

        if token and token.type in ('OPPAR', 'LT_OP'):
            before = self.parser.symstack[-2:]
            if [symbol.type for symbol in before] == ['QUEST', 'ID']:
                raise MythError(TIPS['QUEST'], SYNTAX, before[0].lineno, before[0].char_line)
            if [symbol.type for symbol in before] == ['gives', 'ID']:
                name = before[1].value
                raise MythError(f'A new QUEST says what it gives back at the end, like QUEST {name}() '
                    f'REWARD GOLD. QUEST<GOLD> {name} = other; is for one that exists',
                    SYNTAX, before[1].lineno, before[1].char_line)
            if 'DOT' in wanted:
                raise MythError('Only a name can be called, like add(2, 3). Give this QUEST a '
                    'name first, like QUEST other = ...;', SYNTAX, token.lineno, token.char_line)
        if token and wanted == {'OPPAR'} and self.parser.symstack[-1].type == 'ID' \
                and self.parser.symstack[-2].type in ('QUEST', 'gives'):
            name = self.parser.symstack[-1].value
            raise MythError(f'Say what {name!r} takes between ( ), like {name}(GOLD n)',
                SYNTAX, token.lineno, token.char_line)
        if token and wanted == {'ID'} and [s.type for s in self.parser.symstack[-3:]] == ['QUEST', 'ID', 'LT_OP']:
            raise MythError('Between these < > goes a new name that can be any type, like T. What a '
                'QUEST gives back comes at the end, like REWARD GOLD', SYNTAX, token.lineno, token.char_line)
        if token and token.type == 'REWARD' and wanted == {'COMMA', 'CLPAR'}:
            raise MythError('For a QUEST in a parameter, write what it gives back between < >, '
                'like QUEST<GOLD> how(GOLD n)', SYNTAX, token.lineno, token.char_line)
        if token and token.type == 'OPCURL' and not wanted & {'OPCOLUMN', 'CLCOLUMN', 'OLYMPUS'}:
            raise MythError('{ } can only fill an array where it gets its name, like '
                'GOLD list[] = {1, 2};', SYNTAX, token.lineno, token.char_line)
        if token and wanted == {'CLBRACK'} and last.type == 'OPBRACK':
            raise MythError('Any size fits here, so leave it out and write []',
                SYNTAX, token.lineno, token.char_line)

        # Where a block could end, nothing is missing: the token is just wrong.
        missing = None
        if not wanted & {'CLCOLUMN', 'OLYMPUS', '$end'}:
            missing = next((t for t in REPAIRS if t in wanted), None)

        if token is None:
            if missing:
                message = f"Missing '{REPAIRS[missing]}' at the end of the program"
            else:
                message = "The program ended too early. Is a block missing its '|>|'?"
            raise MythError(message, SYNTAX, line, char_line)
        if not missing:
            raise MythError(self.explain(token, wanted), SYNTAX, token.lineno, token.char_line)

        self.ERROR_LIST.append(MythError(
            f"Missing '{REPAIRS[missing]}' after {last.value!r}", SYNTAX, line, char_line))
        added = type(token)()
        added.type, added.value = missing, REPAIRS[missing]
        added.lineno, added.lexpos, added.char_line = line, last.lexpos, char_line
        added.after = last
        self.pending.appendleft(token)
        self.next_token = added
        self.parser.errok()
        return added

    def accepts(self, token_type):
        """Would the parser take this token now? Tries it on a copy of the stack."""
        parser, stack = self.parser, list(self.parser.statestack)
        while True:
            action = parser.action[stack[-1]].get(token_type)
            if action is None or action >= 0:
                return action is not None
            rule = parser.productions[-action]
            if rule.len:
                del stack[-rule.len:]
            stack.append(parser.goto[stack[-1]][rule.name])

    def explain(self, token, wanted):
        if wanted == {'$end'}:
            return f'Nothing can come after the OLYMPUS block, but found {token.value!r}'
        if token.type in TIPS:
            return TIPS[token.type]
        if 'OLYMPUS' in wanted:
            if token.type == 'OPCOLUMN':
                return "OLYMPUS keyword is missing before '|<|'"
            return (f"{token.value!r} can't be used here. Only declarations, CHESTs, "
                    'QUESTs and SUMMONs can come before the OLYMPUS block')
        if wanted == {'TEXT'}:
            return 'SUMMON needs the name of a file, like SUMMON "basics";'
        for word in ('++', '--'):
            if word in self.just_read:
                return f'Mythos has no {word}. Write x {word[0]}= 1; instead'
        if 'NUM' in wanted and 'CLCOLUMN' not in wanted:
            return f'Expected a value but found {token.value!r}'
        if 'ID' in wanted and wanted <= {'ID', 'OPPAR'}:
            reserved = ', which is a reserved word' if token.type in RESERVED_WORDS_LIST else ''
            return f'Expected a name but found {token.value!r}{reserved}'
        if wanted == {'OPCOLUMN'}:
            return f"Expected '|<|' to open a block but found {token.value!r}"
        if wanted == {'OPCURL'}:
            return ("With a size, the values go in { }. To use another array, leave "
                    'the size out: GOLD a[] = other;')
        if wanted == {'OPPAR'}:
            return f"Expected '(' but found {token.value!r}"
        return f'Unexpected {token.value!r}'

    # Plumbing

    def __init__(self):
        self.ERROR_LIST = []
        self.parser = yacc.yacc(module=self, start=self.start,
            errorlog=yacc.PlyLogger(self))
        self.grammar_problems = ''.join(self.grammar_log)

    # PLY writes its warnings to this object as if it were a file. A clean
    # grammar writes nothing, and the tests make sure of that.
    grammar_log = ()

    def write(self, text):
        self.grammar_log += (text,)

    def at(self, p, index):
        token = p.slice[index]
        return token.lineno, token.char_line

    def token(self):
        """Next token for the parser. ``last_token`` is the one before it."""
        self.last_token = self.next_token
        self.next_token = self.pending.popleft() if self.pending else None
        if self.next_token:
            self.just_read = (self.just_read + self.next_token.value)[-3:]
        return self.next_token

    def input(self, data):
        """PLY calls this on its lexer. The tokens are already waiting."""

    def parse(self, tokens):
        """Return ``(tree, errors)``. ``tree`` is None when there are errors."""
        self.ERROR_LIST = []
        self.last_token = self.next_token = None
        self.pending = deque(with_aliases(tokens))
        self.just_read = ''  # the last characters, for explain
        tree = None
        try:
            tree = self.parser.parse(lexer=self)
        except MythError as error:
            self.ERROR_LIST.append(error)
        return (None if self.ERROR_LIST else tree), self.ERROR_LIST


def with_aliases(tokens):
    """After SUMMON "arena" AS a; the three tokens of a.hit become one name, so
    that it fits wherever a name does: a.hit(), a.total and a.Hero hero; The
    same goes for std.files.read, which is the name of a file and what is in it."""
    first_names = [name.split('.') for name in LIBRARY if '.' in name]
    for word, text, after, alias in zip(*(tokens[i:] for i in range(4))):
        if word.type == 'SUMMON' and text.type == 'TEXT':
            names = [alias.value] if after.type == 'AS' else file_name(text.value).split('.')
            if after.type == 'AS' or len(names) > 1:
                first_names.append(names)
    starts = {}
    for names in first_names:
        starts.setdefault(names[0], []).append(names)

    found, at = [], 0
    while at < len(tokens):
        token, size = tokens[at], 1
        if token.type == 'ID' and token.value in starts and not (at and tokens[at - 1].type == 'DOT'):
            for names in starts[token.value]:
                # The names of the file, and the one that is wanted from it
                parts = tokens[at:at + 2 * len(names) + 1]
                if len(parts) == 2 * len(names) + 1 and all(part.type == 'DOT' for part in parts[1::2]) \
                        and [part.value for part in parts[:-1:2]] == names and parts[-1].type == 'ID':
                    size = max(size, len(parts))
        if size > 1:
            whole = type(token)()
            whole.type, whole.value = 'ID', ''.join(part.value for part in tokens[at:at + size])
            whole.lineno, whole.lexpos, whole.char_line = token.lineno, token.lexpos, token.char_line
            token = whole
        found.append(token)
        at += size
    return found


def file_name(text):
    """SUMMON "heroes"; and SUMMON "heroes.myth"; mean the same, and so do
    "monsters.sea" and "monsters/sea"."""
    return re.sub(r'[/\\\\]+', '.', text[1:-1].removesuffix('.myth')).strip('.')


def unescape(text):
    return re.sub(r'\\(.)', lambda escape: ESCAPES[escape[1]], text[1:-1])
