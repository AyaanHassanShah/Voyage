"""PLY grammar for Voyage programs and statements, and the parser built from it.

PDF phase: Phase 3 (syntax analysis: LALR(1) parsing with YACC, syntax error handling).
Concept: LALR(1) parsing with a parser generator (Dragon Book 4.9, "Parser Generators");
syntax-directed AST construction (5.3.1); error recovery with the `error` token (4.9.4).

PLY reads each `p_` method's docstring as productions and builds an LALR(1) table; the
method body is the semantic action that builds the AST node (expressions are in
`expr_rules.py`). The grammar has no shift/reduce or reduce/reduce conflicts, so no
precedence declarations are used. On a syntax error `p_error` reports the unexpected
token and the expected ones, or a clearer message for a common mistake
(`syntax_hints.py`); productions `stmt : error DOT | error END` then let PLY
resynchronize at the next `.` or `end` and continue, so several errors can be reported.
"""

import io
from pathlib import Path

from ply import yacc

from voyage.diagnostics import DiagnosticBag
from voyage.lexer.tokens import PARSER_TOKEN_KINDS, Token, TokenKind
from voyage.parser import ast
from voyage.parser.expr_rules import ExpressionRules
from voyage.parser.plyadapter import PlyToken, TokenStream, describe_expected, describe_token
from voyage.parser.syntax_hints import syntax_hint

BUILD_DIR = Path(__file__).resolve().parents[2] / "build"

# Tokens that open a block; used to say which block is unclosed at end of file.
_BLOCK_OPENERS = {"LAUNCH": "'halt'", "MISSION": "'end'", "IF": "'end'",
                  "ORBIT": "'end' (or 'again while ...')", "AIM": "'end'"}


class VoyageGrammar(ExpressionRules):
    """The productions for programs and statements (expressions come from the mixin)."""

    tokens = [kind.value for kind in PARSER_TOKEN_KINDS]
    start = "program"

    def __init__(self) -> None:
        self.diagnostics = DiagnosticBag()
        self.eof_token: Token | None = None
        self.token_list: list[Token] = []   # the tokens being parsed, for the hints
        self.lr = None   # the PLY parser, set by VoyageParser; p_error reads its stacks

    def _report(self, code: str, message: str, line: int, col: int) -> None:
        self.diagnostics.error(code, message, line, col)

    # --- program structure ------------------------------------------------------------

    def p_program(self, p):
        '''program : top_items'''
        p[0] = ast.Program(1, 1, items=p[1])

    def p_top_items_more(self, p):
        '''top_items : top_items top_item'''
        p[0] = p[1] if p[2] is None else p[1] + [p[2]]

    def p_top_items_none(self, p):
        '''top_items : empty'''
        p[0] = []

    def p_top_item(self, p):
        '''top_item : declaration
                    | mission
                    | launch_block'''
        p[0] = p[1]

    def p_top_item_error(self, p):
        '''top_item : error DOT
                    | error END'''
        p[0] = None   # PLY recovered here; the error was already reported

    def p_launch_block(self, p):
        '''launch_block : LAUNCH stmts HALT'''
        p[0] = ast.Launch(p[1].line, p[1].col, body=p[2])

    def p_mission_with_result(self, p):
        '''mission : MISSION type_name ID LPAREN params RPAREN stmts END'''
        p[0] = ast.Mission(p[1].line, p[1].col, name=p[3].lexeme,
                           result_type=p[2].lexeme, params=p[5], body=p[7])

    def p_mission_without_result(self, p):
        '''mission : MISSION ID LPAREN params RPAREN stmts END'''
        p[0] = ast.Mission(p[1].line, p[1].col, name=p[2].lexeme,
                           result_type=None, params=p[4], body=p[6])

    def p_params(self, p):
        '''params : param_list
                  | empty'''
        p[0] = p[1] if p[1] is not None else []

    def p_param_list_one(self, p):
        '''param_list : param'''
        p[0] = [p[1]]

    def p_param_list_more(self, p):
        '''param_list : param_list COMMA param'''
        p[0] = p[1] + [p[3]]

    def p_param_scalar(self, p):
        '''param : type_name ID'''
        p[0] = ast.Param(p[2].line, p[2].col, type_name=p[1].lexeme, name=p[2].lexeme,
                         is_array=False)

    def p_param_array(self, p):
        '''param : type_name ID LBRACKET RBRACKET'''
        p[0] = ast.Param(p[2].line, p[2].col, type_name=p[1].lexeme, name=p[2].lexeme,
                         is_array=True)

    # --- declarations -----------------------------------------------------------------

    def p_declaration_scalar(self, p):
        '''declaration : type_name ID DOT'''
        p[0] = ast.VarDecl(p[2].line, p[2].col, type_name=p[1].lexeme, name=p[2].lexeme,
                           init=None)

    def p_declaration_scalar_init(self, p):
        '''declaration : type_name ID ASSIGN initializer DOT'''
        p[0] = ast.VarDecl(p[2].line, p[2].col, type_name=p[1].lexeme, name=p[2].lexeme,
                           init=p[4])

    def p_declaration_array(self, p):
        '''declaration : type_name ID LBRACKET array_size RBRACKET DOT'''
        p[0] = ast.ArrayDecl(p[2].line, p[2].col, type_name=p[1].lexeme, name=p[2].lexeme,
                             size=p[4], init=None)

    def p_declaration_array_init(self, p):
        '''declaration : type_name ID LBRACKET array_size RBRACKET ASSIGN initializer DOT'''
        p[0] = ast.ArrayDecl(p[2].line, p[2].col, type_name=p[1].lexeme, name=p[2].lexeme,
                             size=p[4], init=p[7])

    def p_array_size(self, p):
        '''array_size : expr
                      | empty'''
        # Any expression parses here; the checker insists on a positive int literal (S370).
        p[0] = p[1]

    def p_initializer(self, p):
        '''initializer : expr
                       | array_literal'''
        p[0] = p[1]

    def p_array_literal_empty(self, p):
        '''array_literal : LBRACKET RBRACKET'''
        p[0] = ast.ArrayLit(p[1].line, p[1].col, elements=[])

    def p_array_literal(self, p):
        '''array_literal : LBRACKET expr_list RBRACKET'''
        p[0] = ast.ArrayLit(p[1].line, p[1].col, elements=p[2])

    # --- statement lists --------------------------------------------------------------

    def p_stmts_more(self, p):
        '''stmts : stmts stmt'''
        p[0] = p[1] if p[2] is None else p[1] + [p[2]]

    def p_stmts_none(self, p):
        '''stmts : empty'''
        p[0] = []

    def p_stmt(self, p):
        '''stmt : declaration
                | assign_stmt
                | if_stmt
                | orbit_stmt
                | aim_stmt
                | eject_stmt
                | skip_stmt
                | swap_stmt
                | beam_stmt
                | listen_stmt
                | land_stmt
                | call_stmt'''
        p[0] = p[1]

    def p_stmt_error(self, p):
        '''stmt : error DOT
                | error END'''
        p[0] = None   # resynchronized at '.' or 'end'; the error was already reported

    # --- simple statements ------------------------------------------------------------

    def p_assign_stmt(self, p):
        '''assign_stmt : ref assign_op expr DOT'''
        p[0] = ast.Assign(p[2].line, p[2].col, target=p[1], op=p[2].lexeme, value=p[3])

    def p_assign_op(self, p):
        '''assign_op : ASSIGN
                     | PLUSEQ
                     | MINUSEQ
                     | STAREQ
                     | SLASHEQ
                     | PERCENTEQ'''
        p[0] = p[1]

    def p_eject_stmt(self, p):
        '''eject_stmt : EJECT DOT'''
        p[0] = ast.Eject(p[1].line, p[1].col)

    def p_skip_stmt(self, p):
        '''skip_stmt : SKIP DOT'''
        p[0] = ast.Skip(p[1].line, p[1].col)

    def p_swap_stmt(self, p):
        '''swap_stmt : SWAP expr COMMA expr DOT'''
        # Any expressions parse; the checker requires variables or elements (S381).
        p[0] = ast.Swap(p[1].line, p[1].col, left=p[2], right=p[4])

    def p_beam_stmt(self, p):
        '''beam_stmt : BEAM expr_list DOT'''
        p[0] = ast.Beam(p[1].line, p[1].col, items=p[2])

    def p_beam_stmt_empty(self, p):
        '''beam_stmt : BEAM DOT'''
        p[0] = ast.Beam(p[1].line, p[1].col, items=[])

    def p_listen_stmt(self, p):
        '''listen_stmt : LISTEN ref DOT'''
        p[0] = ast.Listen(p[1].line, p[1].col, target=p[2])

    def p_land_stmt_value(self, p):
        '''land_stmt : LAND expr DOT'''
        p[0] = ast.Land(p[1].line, p[1].col, value=p[2])

    def p_land_stmt_bare(self, p):
        '''land_stmt : LAND DOT'''
        p[0] = ast.Land(p[1].line, p[1].col, value=None)

    def p_call_stmt(self, p):
        '''call_stmt : call DOT'''
        p[0] = ast.CallStmt(p[1].line, p[1].col, call=p[1])

    # --- if / elif / else -------------------------------------------------------------

    def p_if_stmt(self, p):
        '''if_stmt : IF expr THEN stmts elif_list else_part END'''
        first = ast.CondBranch(p[1].line, p[1].col, cond=p[2], body=p[4])
        p[0] = ast.If(p[1].line, p[1].col, branches=[first] + p[5], else_body=p[6])

    def p_elif_list_more(self, p):
        '''elif_list : elif_list ELIF expr THEN stmts'''
        p[0] = p[1] + [ast.CondBranch(p[2].line, p[2].col, cond=p[3], body=p[5])]

    def p_elif_list_none(self, p):
        '''elif_list : empty'''
        p[0] = []

    def p_else_part(self, p):
        '''else_part : ELSE stmts'''
        p[0] = p[2]

    def p_else_part_none(self, p):
        '''else_part : empty'''
        p[0] = None

    # --- the four orbit loops ---------------------------------------------------------
    # The token after `orbit` tells them apart: `while` (while loop), a name followed by
    # `from` (for loop), an expression followed by `times` (count loop), or statements
    # followed by `again while` (do-while). The do-while body uses `do_body`, which
    # never starts with an empty list, so that after `orbit` the parser can shift the
    # first token of either a statement or an expression without having to decide early.

    def p_orbit_while(self, p):
        '''orbit_stmt : ORBIT WHILE expr stmts END'''
        p[0] = ast.WhileLoop(p[1].line, p[1].col, cond=p[3], body=p[4])

    def p_orbit_from(self, p):
        '''orbit_stmt : ORBIT ID FROM add_expr TO add_expr step stmts END'''
        p[0] = ast.ForLoop(p[1].line, p[1].col, var=p[2].lexeme, start=p[4], stop=p[6],
                           step=p[7], body=p[8])

    def p_orbit_times(self, p):
        '''orbit_stmt : ORBIT expr TIMES stmts END'''
        p[0] = ast.TimesLoop(p[1].line, p[1].col, count=p[2], body=p[4])

    def p_orbit_do_while(self, p):
        '''orbit_stmt : ORBIT do_body AGAIN WHILE expr DOT'''
        p[0] = ast.DoWhile(p[1].line, p[1].col, body=p[2], cond=p[5])

    def p_orbit_do_while_empty(self, p):
        '''orbit_stmt : ORBIT AGAIN WHILE expr DOT'''
        p[0] = ast.DoWhile(p[1].line, p[1].col, body=[], cond=p[4])

    def p_step(self, p):
        '''step : BY add_expr'''
        # Any arithmetic expression parses; the checker wants a nonzero int literal.
        p[0] = p[2]

    def p_step_none(self, p):
        '''step : empty'''
        p[0] = None

    def p_do_body_one(self, p):
        '''do_body : stmt'''
        p[0] = [] if p[1] is None else [p[1]]

    def p_do_body_more(self, p):
        '''do_body : do_body stmt'''
        p[0] = p[1] if p[2] is None else p[1] + [p[2]]

    # --- aim (switch) -----------------------------------------------------------------
    # Labels parse as any expressions and `hit`/`miss` arms in any order, so the
    # checker can give the precise errors S361-S365 instead of a generic syntax error.

    def p_aim_stmt(self, p):
        '''aim_stmt : AIM expr arms END'''
        p[0] = ast.Aim(p[1].line, p[1].col, subject=p[2], arms=p[3])

    def p_arms_one(self, p):
        '''arms : arm'''
        p[0] = [p[1]]

    def p_arms_more(self, p):
        '''arms : arms arm'''
        p[0] = p[1] + [p[2]]

    def p_arm_hit(self, p):
        '''arm : HIT expr_list stmts'''
        p[0] = ast.AimArm(p[1].line, p[1].col, kind="hit", labels=p[2], body=p[3])

    def p_arm_miss(self, p):
        '''arm : MISS stmts'''
        p[0] = ast.AimArm(p[1].line, p[1].col, kind="miss", labels=[], body=p[2])

    # --- syntax errors ----------------------------------------------------------------

    def p_error(self, tok):
        """Called by PLY with the unexpected token (None at end of input)."""
        state = self.lr.statestack[-1]
        expected = describe_expected(sorted(self.lr.action[state]))
        if tok is None:
            self._report_end_of_file(expected)
            return
        token: Token = tok.value
        previous = self.token_list[tok.lexpos - 1] if tok.lexpos > 0 else None
        hint = syntax_hint(self._statement_symbols(), token, previous,
                           "DOT" in self.lr.action[state])
        if hint is not None:
            self._report(hint.code, hint.message, hint.line, hint.col)
            return
        message = f"unexpected {describe_token(token)}"
        if expected is not None:
            message += f"; expected {expected}"
        self._report("P201", message, token.line, token.col)

    def _statement_symbols(self) -> list:
        """The parse-stack symbols of the statement being parsed: those after the last
        statement list (`stmts`, or `top_items` at the top level)."""
        stack = self.lr.symstack
        for index in range(len(stack) - 1, -1, -1):
            if stack[index].type in ("stmts", "top_items"):
                return list(stack[index + 1:])
        return list(stack[1:])

    def _report_end_of_file(self, expected: str | None) -> None:
        message = "unexpected end of file"
        opener = self._innermost_open_block()
        if opener is not None:
            closer = _BLOCK_OPENERS[opener.kind.value]
            message += (f": the '{opener.lexeme}' block from line {opener.line} "
                        f"is missing its {closer}")
        elif expected is not None:
            message += f"; expected {expected}"
        self._report("P202", message, self.eof_token.line, self.eof_token.col)

    def _innermost_open_block(self) -> Token | None:
        """The last block keyword still on the parse stack. A finished block has been
        reduced to a nonterminal, so any opener left on the stack is unclosed."""
        # Terminals sit on PLY's symbol stack as the PlyTokens we gave it.
        for symbol in reversed(self.lr.symstack):
            if isinstance(symbol, PlyToken) and symbol.type in _BLOCK_OPENERS:
                return symbol.value
        return None


class VoyageParser:
    """An LALR(1) parser for Voyage, built once and reused."""

    def __init__(self) -> None:
        self.grammar = VoyageGrammar()
        # Tables are built in memory; `write_parser_files` writes parser.out/parsetab.py.
        self.lr = yacc.yacc(module=self.grammar, start="program", debug=False,
                            write_tables=False, errorlog=yacc.NullLogger())
        self.grammar.lr = self.lr

    def parse(self, tokens: list[Token], diagnostics: DiagnosticBag) -> ast.Program | None:
        """Parse a token list (ending with EOF). Errors go into `diagnostics`; the result
        is None if PLY could not recover at all."""
        self.grammar.diagnostics = diagnostics
        self.grammar.eof_token = tokens[-1]
        # PlyToken.lexpos is the index in this list (EOF is not given to PLY).
        self.grammar.token_list = [t for t in tokens if t.kind is not TokenKind.EOF]
        return self.lr.parse(lexer=TokenStream(tokens))


_PARSER: VoyageParser | None = None


def get_parser() -> VoyageParser:
    """The shared parser (building the LALR tables takes a moment, so do it once)."""
    global _PARSER
    if _PARSER is None:
        _PARSER = VoyageParser()
    return _PARSER


def parse_tokens(tokens: list[Token], diagnostics: DiagnosticBag) -> ast.Program | None:
    return get_parser().parse(tokens, diagnostics)


def write_parser_files(output_dir: Path = BUILD_DIR) -> tuple[list[Path], str]:
    """Build the tables again with PLY's debug output on, writing `parser.out` (every
    LALR state, and any conflicts) and `parsetab.py` into `output_dir`. Returns the
    files written and PLY's warning log (empty when the grammar is clean)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    log = io.StringIO()
    # We open parser.out ourselves (instead of letting PLY do it) so that it is
    # closed, and therefore completely written, when this function returns.
    with open(output_dir / "parser.out", "w", encoding="utf-8", newline="\n") as debug_file:
        yacc.yacc(module=VoyageGrammar(), start="program", debug=True,
                  debuglog=yacc.PlyLogger(debug_file), outputdir=str(output_dir),
                  write_tables=True, tabmodule="parsetab", errorlog=yacc.PlyLogger(log))
    return [output_dir / "parser.out", output_dir / "parsetab.py"], log.getvalue()
