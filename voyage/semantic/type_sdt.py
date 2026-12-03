"""Type checking as an S-attributed SDT, in the Lecture 10 table format.

PDF phase: Phase 4 (type checking, syntax-directed translation).
Concept: a type checker written as semantic rules that synthesize E.type (Lecture 10,
"Type Checking": Expressions, Statements, Functions; Dragon Book 6.5).

`TYPE_RULES` is the checker's rule set in the lecture's three columns, Type | Grammar
Rule | Semantic Rules, with Voyage's productions (the lecture's names in brackets).
`expression_rows` applies the rules to one checked expression bottom-up and returns one
row per node: Production | Semantic rule | Value, the value being the type the checker
computed. `annotated_type_tree` shows the same as a tree, e.g. for `(8 + 8) == 8`.
"""

from voyage.parser import ast
from voyage.parser.ast_printer import expression_text, operand_parentheses
from voyage.parser.syntax_tree import TreeNode, format_syntax_tree
from voyage.semantic.symbol_view import pipe_table
from voyage.semantic.types import type_expression

ERR = "type_error"
NUMERIC = "if E1.type == integer and E2.type == integer then integer else if E1.type ∈ " \
          "{integer, real} and E2.type ∈ {integer, real} then real else type_error"
PLUS = NUMERIC.replace(" else type_error", " else if E1.type == string and E2.type == "
                       "string then string else type_error")
MOD = f"if E1.type == integer and E2.type == integer then integer else {ERR}"
RELATION = f"if E1.type, E2.type ∈ {{integer, real}} or both char then boolean else {ERR}"
EQUALITY = f"if E1.type ≡ E2.type or both ∈ {{integer, real}} then boolean else {ERR}"
LOGIC = f"if E1.type == boolean and E2.type == boolean then boolean else {ERR}"
NOT = f"if E1.type == boolean then boolean else {ERR}"
MINUS = f"if E1.type ∈ {{integer, real}} then E1.type else {ERR}"
INDEX = f"if E2.type == integer and E1.type == array(s, t) then t else {ERR}"
CALL = f"if E2.type == s and E1.type == s → t then t else {ERR}"
RANGE = f"if E1, E2, E3 are all numbers or all char then boolean else {ERR}"

# (group, production, rule): the group is printed on its first row only.
TYPE_RULES: list[tuple[str, str, str]] = [
    ("Expressions", "E → literal [`c`, 'text']", "E.type = char (or string)"),
    ("Expressions", "E → num", "E.type = integer (real for 2.5)"),
    ("Expressions", "E → on | off", "E.type = boolean"),
    ("Expressions", "E → id", "E.type = lookup(id.entry)"),
    ("Expressions", "E → E1 + E2", PLUS),
    ("Expressions", "E → E1 - E2 | E1 * E2 | E1 / E2", NUMERIC),
    ("Expressions", "E → E1 % E2 [mod]", MOD),
    ("Expressions", "E → E1 relop E2 [<, <=, >, >=]", RELATION),
    ("Expressions", "E → E1 == E2 | E1 != E2", EQUALITY),
    ("Expressions", "E → E1 and E2 | E1 or E2", LOGIC),
    ("Expressions", "E → not E1", NOT),
    ("Expressions", "E → - E1", MINUS),
    ("Expressions", "E → E1 [ E2 ]", INDEX),
    ("Expressions", "E → E1 in E2 to E3", RANGE),
    ("Expressions", "E → T ( E1 ) [cast]", f"E.type = if E1.type may be cast to T then T else {ERR}"),
    ("Expressions", "E → * E1 [pointer]", "not in Voyage: it has no pointers"),
    ("Statements", "S → id = E [id := E]",
     f"S.type = if id.type == E.type (or E widens to it) then void else {ERR}"),
    ("Statements", "S → if E then S1 end", f"S.type = if E.type == boolean then S1.type else {ERR}"),
    ("Statements", "S → orbit while E S1 end [while E do S1]",
     f"S.type = if E.type == boolean then S1.type else {ERR}"),
    ("Statements", "S → orbit id from E1 to E2 S1 end [for]",
     f"S.type = if E1.type == integer and E2.type == integer then S1.type else {ERR}"),
    ("Statements", "S → aim E ... end [switch]",
     f"S.type = if E.type ∈ {{integer, char}} and every label has E.type then void else {ERR}"),
    ("Statements", "S → land E [return E]",
     f"S.type = if E.type == the mission's result type then void else {ERR}"),
    ("Statements", "S → S1 . S2 [S1 ; S2]",
     f"S.type = if S1.type == void and S2.type == void then void else {ERR}"),
    ("Functions", "E → E1 ( E2 ) [call]", CALL),
]


def format_type_rules() -> list[str]:
    rows = []
    previous = ""
    for group, production, rule in TYPE_RULES:
        rows.append([group if group != previous else "", production, rule])
        previous = group
    return pipe_table(["Type", "Grammar Rule", "Semantic Rules"], rows)


def _rule(expr: ast.Expr) -> tuple[str, str, list[ast.Expr]]:
    """(production, semantic rule, operands) of one checked expression node."""
    if isinstance(expr, (ast.IntLit, ast.RealLit)):
        return "E → num", f"E.type = {type_expression(expr.vtype)}", []
    if isinstance(expr, (ast.StrLit, ast.ChrLit)):
        return "E → literal", f"E.type = {type_expression(expr.vtype)}", []
    if isinstance(expr, ast.BitLit):
        return "E → on | off", "E.type = boolean", []
    if isinstance(expr, ast.NameRef):
        return "E → id", "E.type = lookup(id.entry)", []
    if isinstance(expr, ast.IndexRef):
        return "E → E1 [ E2 ]", INDEX, [expr.index]
    if isinstance(expr, ast.Call):
        return "E → E1 ( E2 )", CALL, list(expr.args)
    if isinstance(expr, ast.Cast):
        if expr.implicit:
            return "E → E1 (widened)", "E.type = real (implicit int to real)", [expr.operand]
        return f"E → {expr.type_name} ( E1 )", "E.type = the cast's type", [expr.operand]
    if isinstance(expr, ast.Unary):
        if expr.op == "not":
            return "E → not E1", NOT, [expr.operand]
        return "E → - E1", MINUS, [expr.operand]
    if isinstance(expr, ast.InRange):
        return "E → E1 in E2 to E3", RANGE, [expr.value, expr.low, expr.high]
    rules = {"+": PLUS, "-": NUMERIC, "*": NUMERIC, "/": NUMERIC, "%": MOD,
             "and": LOGIC, "or": LOGIC, "==": EQUALITY, "!=": EQUALITY}
    return f"E → E1 {expr.op} E2", rules.get(expr.op, RELATION), [expr.left, expr.right]


def _type(expr: ast.Expr) -> str:
    return "–" if expr.vtype is None else type_expression(expr.vtype)


def expression_rows(expr: ast.Expr) -> list[list[str]]:
    """Production | Semantic rule | Value, bottom-up (operands before their operator;
    a parenthesized operand adds `E → ( E1 )` with E.type = E1.type)."""
    production, rule, operands = _rule(expr)
    wrapped = operand_parentheses(expr) or [False] * len(operands)
    rows: list[list[str]] = []
    for operand, parenthesized in zip(operands, wrapped):
        rows += expression_rows(operand)
        if parenthesized:
            rows.append(["E → ( E1 )", "E.type = E1.type", _type(operand)])
    return rows + [[production, rule, _type(expr)]]


def format_expression_rows(expr: ast.Expr) -> list[str]:
    return pipe_table(["Production", "Semantic rule", "Value"], expression_rows(expr))


def annotated_type_tree(expr: ast.Expr) -> TreeNode:
    """The annotated parse tree: `E  E.type = boolean` over its operands and operators."""
    _, _, operands = _rule(expr)
    wrapped = operand_parentheses(expr) or [False] * len(operands)
    children: list[TreeNode] = []
    for operand, parenthesized in zip(operands, wrapped):
        child = annotated_type_tree(operand)
        if parenthesized:
            child = TreeNode(f"E  E.type = {_type(operand)}   ( E1 )", [child])
        children.append(child)
    if isinstance(expr, ast.Binary):
        children.insert(1, TreeNode(expr.op))
    elif isinstance(expr, ast.Unary):
        children.insert(0, TreeNode(expr.op))
    elif not operands:
        children.append(TreeNode(expression_text(expr)))
    return TreeNode(f"E  E.type = {_type(expr)}", children)


def format_type_checking(expressions: list[tuple[str, ast.Expr]]) -> list[str]:
    """The `--sdd` part: the rules, then one table per checked expression."""
    lines = ["Type checking as an S-attributed SDT (Lecture 10)", ""] + format_type_rules()
    for heading, expr in expressions:
        lines += ["", heading] + format_expression_rows(expr)
    return lines


def lecture_example_lines(expr: ast.Expr) -> list[str]:
    """`(8 + 8) == 8`: its rows and its annotated tree (for chapter 4)."""
    return format_expression_rows(expr) + [""] + format_syntax_tree(annotated_type_tree(expr))
