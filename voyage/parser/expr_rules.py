"""PLY grammar rules for Voyage expressions (stratified by precedence level).

PDF phase: Phase 3 (syntax analysis) and Phase 1 (precedence and associativity).
Concept: an unambiguous expression grammar with one nonterminal per precedence level
(Dragon Book 2.2.6 and 4.1.2); syntax-directed construction of the AST (5.3.1);
error productions (4.1.4).

Levels, loosest first: expr -> or_expr -> and_expr -> not_expr -> eq_expr -> rel_expr ->
add_expr -> mul_expr -> unary_expr -> primary. A left-recursive rule (`add_expr : add_expr
PLUS mul_expr`) makes an operator left-associative; a right-recursive one (`unary_expr :
MINUS unary_expr`) right-associative; taking both operands from the level below
(`rel_expr : add_expr rel_op add_expr`) non-associative. Chained comparisons are caught
by two error productions that report P203 and still build a tree, so parsing continues.

This class is a mixin: `grammar.VoyageGrammar` inherits these rules, and PLY reads the
productions from the methods' docstrings.
"""

from voyage.parser import ast


def _binary(p, op_index: int) -> ast.Binary:
    """Build `left OP right` where p[op_index] is the operator token."""
    op = p[op_index]
    return ast.Binary(op.line, op.col, op=op.lexeme, left=p[op_index - 1], right=p[op_index + 1])


class ExpressionRules:
    """Expression productions. `_report` is provided by `VoyageGrammar`."""

    def _report(self, code: str, message: str, line: int, col: int) -> None:
        raise NotImplementedError

    # --- level 9 to 7: or, and, not -------------------------------------------------

    def p_expr(self, p):
        '''expr : or_expr'''
        p[0] = p[1]

    def p_or_expr_binary(self, p):
        '''or_expr : or_expr OR and_expr'''
        p[0] = _binary(p, 2)

    def p_or_expr_single(self, p):
        '''or_expr : and_expr'''
        p[0] = p[1]

    def p_and_expr_binary(self, p):
        '''and_expr : and_expr AND not_expr'''
        p[0] = _binary(p, 2)

    def p_and_expr_single(self, p):
        '''and_expr : not_expr'''
        p[0] = p[1]

    def p_not_expr_not(self, p):
        '''not_expr : NOT not_expr'''
        p[0] = ast.Unary(p[1].line, p[1].col, op="not", operand=p[2])

    def p_not_expr_single(self, p):
        '''not_expr : eq_expr'''
        p[0] = p[1]

    # --- level 6: == != (non-associative) -------------------------------------------

    def p_eq_expr_binary(self, p):
        '''eq_expr : rel_expr eq_op rel_expr'''
        p[0] = _binary(p, 2)

    def p_eq_expr_single(self, p):
        '''eq_expr : rel_expr'''
        p[0] = p[1]

    def p_eq_expr_chain(self, p):
        '''eq_expr : equality_chain'''
        p[0] = p[1]

    def p_equality_chain_start(self, p):
        '''equality_chain : rel_expr eq_op rel_expr eq_op rel_expr'''
        # Error production: `a == b == c` is not Voyage, but recognizing it lets us
        # give a precise message instead of "unexpected '=='".
        self._report_chain(p[2], p[4])
        p[0] = ast.Binary(p[4].line, p[4].col, op=p[4].lexeme, left=_binary(p, 2), right=p[5])

    def p_equality_chain_more(self, p):
        '''equality_chain : equality_chain eq_op rel_expr'''
        p[0] = _binary(p, 2)   # already reported once for this chain

    def p_eq_op(self, p):
        '''eq_op : EQ
                 | NE'''
        p[0] = p[1]

    # --- level 5: < > <= >= and the range test (non-associative) --------------------

    def p_rel_expr_binary(self, p):
        '''rel_expr : add_expr rel_op add_expr'''
        p[0] = _binary(p, 2)

    def p_rel_expr_in(self, p):
        '''rel_expr : add_expr IN add_expr TO add_expr'''
        p[0] = ast.InRange(p[2].line, p[2].col, value=p[1], low=p[3], high=p[5])

    def p_rel_expr_single(self, p):
        '''rel_expr : add_expr'''
        p[0] = p[1]

    def p_rel_expr_chain(self, p):
        '''rel_expr : comparison_chain'''
        p[0] = p[1]

    def p_comparison_chain_start(self, p):
        '''comparison_chain : add_expr rel_op add_expr rel_op add_expr'''
        # Error production for `a < b < c` (see p_equality_chain_start).
        self._report_chain(p[2], p[4])
        p[0] = ast.Binary(p[4].line, p[4].col, op=p[4].lexeme, left=_binary(p, 2), right=p[5])

    def p_comparison_chain_more(self, p):
        '''comparison_chain : comparison_chain rel_op add_expr'''
        p[0] = _binary(p, 2)

    def p_rel_op(self, p):
        '''rel_op : LT
                  | GT
                  | LE
                  | GE'''
        p[0] = p[1]

    def _report_chain(self, first, second) -> None:
        self._report(
            "P203",
            f"comparison operators cannot be chained; write 'a {first.lexeme} b and "
            f"b {second.lexeme} c' instead of 'a {first.lexeme} b {second.lexeme} c'",
            second.line, second.col)

    # --- levels 4 to 2: + -, * / %, unary - -------------------------------------------

    def p_add_expr_binary(self, p):
        '''add_expr : add_expr PLUS mul_expr
                    | add_expr MINUS mul_expr'''
        p[0] = _binary(p, 2)

    def p_add_expr_single(self, p):
        '''add_expr : mul_expr'''
        p[0] = p[1]

    def p_mul_expr_binary(self, p):
        '''mul_expr : mul_expr STAR unary_expr
                    | mul_expr SLASH unary_expr
                    | mul_expr PERCENT unary_expr'''
        p[0] = _binary(p, 2)

    def p_mul_expr_single(self, p):
        '''mul_expr : unary_expr'''
        p[0] = p[1]

    def p_unary_expr_minus(self, p):
        '''unary_expr : MINUS unary_expr'''
        p[0] = ast.Unary(p[1].line, p[1].col, op="-", operand=p[2])

    def p_unary_expr_single(self, p):
        '''unary_expr : primary'''
        p[0] = p[1]

    # --- level 1: literals, names, indexing, calls, casts, parentheses ---------------

    def p_primary_int(self, p):
        '''primary : INT_LIT'''
        p[0] = ast.IntLit(p[1].line, p[1].col, value=p[1].value)

    def p_primary_real(self, p):
        '''primary : REAL_LIT'''
        p[0] = ast.RealLit(p[1].line, p[1].col, value=p[1].value)

    def p_primary_str(self, p):
        '''primary : STR_LIT'''
        p[0] = ast.StrLit(p[1].line, p[1].col, value=p[1].value)

    def p_primary_chr(self, p):
        '''primary : CHR_LIT'''
        p[0] = ast.ChrLit(p[1].line, p[1].col, value=p[1].value)

    def p_primary_bit(self, p):
        '''primary : ON
                   | OFF'''
        p[0] = ast.BitLit(p[1].line, p[1].col, value=p[1].value)

    def p_primary_ref(self, p):
        '''primary : ref
                   | call'''
        p[0] = p[1]

    def p_primary_cast(self, p):
        '''primary : type_name LPAREN expr RPAREN'''
        p[0] = ast.Cast(p[1].line, p[1].col, type_name=p[1].lexeme, operand=p[3])

    def p_primary_paren(self, p):
        '''primary : LPAREN expr RPAREN'''
        p[0] = p[2]   # parentheses only group; the AST does not keep them

    def p_ref_name(self, p):
        '''ref : ID'''
        p[0] = ast.NameRef(p[1].line, p[1].col, name=p[1].lexeme)

    def p_ref_index(self, p):
        '''ref : ID LBRACKET expr RBRACKET'''
        p[0] = ast.IndexRef(p[1].line, p[1].col, name=p[1].lexeme, index=p[3])

    def p_call(self, p):
        '''call : ID LPAREN args RPAREN'''
        p[0] = ast.Call(p[1].line, p[1].col, name=p[1].lexeme, args=p[3])

    def p_args(self, p):
        '''args : expr_list
                | empty'''
        p[0] = p[1] if p[1] is not None else []

    def p_expr_list_one(self, p):
        '''expr_list : expr'''
        p[0] = [p[1]]

    def p_expr_list_more(self, p):
        '''expr_list : expr_list COMMA expr'''
        p[0] = p[1] + [p[3]]

    def p_type_name(self, p):
        '''type_name : INT
                     | REAL
                     | CHR
                     | STR
                     | BIT'''
        p[0] = p[1]   # the keyword token: its lexeme is the type, its position is kept

    def p_empty(self, p):
        '''empty :'''
        p[0] = None
