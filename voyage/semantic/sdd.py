"""Syntax-directed definitions with attribute evaluation (`--sdd`).

PDF phase: Phase 4 (SDD, S-attributed and L-attributed definitions, attribute evaluation).
Concept: annotated parse trees; S-attributed definitions evaluated bottom-up (postorder);
L-attributed definitions with inherited attributes evaluated top-down, left to right
(Dragon Book 5.1, 5.2.3 and 5.2.4).

(a) S-attributed: every expression gets two synthesized attributes, `type` and `val`
(its compile-time value, or "?" when it depends on variables). The expression is shown as
its parse tree under the stratified grammar; a chain of single-child productions such as
expr -> or_expr -> ... -> primary is printed on one line because the copy rules
`A.type = B.type` just pass the attributes up. The number #k is the evaluation order.
(b) L-attributed: the element type inherited by an array initializer list
(L.inh = T.type), and the break/continue labels inherited by loop bodies (S.break,
S.next), evaluated before the body is visited.
"""

from dataclasses import dataclass, field

from voyage import ops
from voyage.parser import ast
from voyage.parser.ast_printer import expression_text

LEVELS = ["expr", "or_expr", "and_expr", "not_expr", "eq_expr", "rel_expr",
          "add_expr", "mul_expr", "unary_expr", "primary"]
LEVEL = {name: index for index, name in enumerate(LEVELS)}
_BINARY_LEVEL = {"or": "or_expr", "and": "and_expr", "==": "eq_expr", "!=": "eq_expr",
                 "<": "rel_expr", ">": "rel_expr", "<=": "rel_expr", ">=": "rel_expr",
                 "+": "add_expr", "-": "add_expr", "*": "mul_expr", "/": "mul_expr",
                 "%": "mul_expr"}
# For each binary level: the level of the left operand and of the right operand.
_OPERAND_LEVELS = {"or_expr": ("or_expr", "and_expr"), "and_expr": ("and_expr", "not_expr"),
                   "eq_expr": ("rel_expr", "rel_expr"), "rel_expr": ("add_expr", "add_expr"),
                   "add_expr": ("add_expr", "mul_expr"), "mul_expr": ("mul_expr", "unary_expr")}


@dataclass
class ParseNode:
    label: str                           # "add_expr" chain text, or a terminal
    expr: ast.Expr | None = None         # None for a terminal
    children: list["ParseNode"] = field(default_factory=list)
    order: int = 0                       # evaluation order of the semantic rule


def constant_value(expr: ast.Expr) -> ops.Value | None:
    """The compile-time value of an expression, or None if it depends on variables,
    calls, or would raise a run-time error."""
    if isinstance(expr, (ast.IntLit, ast.RealLit, ast.StrLit, ast.ChrLit, ast.BitLit)):
        return expr.value
    try:
        if isinstance(expr, ast.Unary):
            operand = constant_value(expr.operand)
            return None if operand is None else ops.unary(expr.op, operand)
        if isinstance(expr, ast.Binary):
            left, right = constant_value(expr.left), constant_value(expr.right)
            if left is None or right is None:
                return None
            return ops.binary(expr.op, left, right)
        if isinstance(expr, ast.Cast):
            operand = constant_value(expr.operand)
            return None if operand is None else ops.cast(expr.type_name, operand)
        if isinstance(expr, ast.InRange):
            parts = [constant_value(e) for e in (expr.value, expr.low, expr.high)]
            return None if None in parts else ops.in_range(*parts)
    except ops.VoyageRuntimeError:
        return None
    return None


def _natural_level(expr: ast.Expr) -> str:
    if isinstance(expr, ast.Binary):
        return _BINARY_LEVEL[expr.op]
    if isinstance(expr, ast.InRange):
        return "rel_expr"
    if isinstance(expr, ast.Unary):
        return "not_expr" if expr.op == "not" else "unary_expr"
    return "primary"


def _strip_implicit(expr: ast.Expr) -> ast.Expr:
    # Implicit widenings are added by the checker; they are not part of the parse tree.
    while isinstance(expr, ast.Cast) and expr.implicit:
        expr = expr.operand
    return expr


def _terminal(text: str) -> ParseNode:
    return ParseNode(text)


def parse_tree(expr: ast.Expr, required: str = "expr") -> ParseNode:
    """Rebuild the parse tree of an expression from its AST, starting at nonterminal
    `required`. Parentheses reappear where a looser operator sits below a tighter one."""
    expr = _strip_implicit(expr)
    natural = _natural_level(expr)
    if LEVEL[natural] < LEVEL[required]:
        chain = " -> ".join(LEVELS[LEVEL[required]:])
        inner = parse_tree(expr, "expr")
        return ParseNode(chain, expr, [_terminal("'('"), inner, _terminal("')'")])
    chain = " -> ".join(LEVELS[LEVEL[required]:LEVEL[natural] + 1])
    return ParseNode(chain, expr, _children(expr, natural))


def _children(expr: ast.Expr, level: str) -> list[ParseNode]:
    if isinstance(expr, ast.Binary):
        left_level, right_level = _OPERAND_LEVELS[level]
        return [parse_tree(expr.left, left_level), _terminal(f"'{expr.op}'"),
                parse_tree(expr.right, right_level)]
    if isinstance(expr, ast.InRange):
        return [parse_tree(expr.value, "add_expr"), _terminal("'in'"),
                parse_tree(expr.low, "add_expr"), _terminal("'to'"),
                parse_tree(expr.high, "add_expr")]
    if isinstance(expr, ast.Unary):
        operand_level = "not_expr" if expr.op == "not" else "unary_expr"
        return [_terminal(f"'{expr.op}'"), parse_tree(expr.operand, operand_level)]
    if isinstance(expr, ast.IndexRef):
        return [_terminal(f"ID {expr.name}"), _terminal("'['"), parse_tree(expr.index),
                _terminal("']'")]
    if isinstance(expr, ast.Call):
        children = [_terminal(f"ID {expr.name}"), _terminal("'('")]
        for number, arg in enumerate(expr.args):
            if number > 0:
                children.append(_terminal("','"))
            children.append(parse_tree(arg))
        return children + [_terminal("')'")]
    if isinstance(expr, ast.Cast):
        return [_terminal(f"type_name -> {expr.type_name.upper()}"), _terminal("'('"),
                parse_tree(expr.operand), _terminal("')'")]
    if isinstance(expr, ast.NameRef):
        return [_terminal(f"ID {expr.name}")]
    kind = {ast.IntLit: "INT_LIT", ast.RealLit: "REAL_LIT", ast.StrLit: "STR_LIT",
            ast.ChrLit: "CHR_LIT", ast.BitLit: "ON/OFF"}[type(expr)]
    return [_terminal(f"{kind} {expression_text(expr)}")]


def _number_postorder(node: ParseNode, counter: list[int]) -> None:
    for child in node.children:
        _number_postorder(child, counter)
    if node.expr is not None:
        counter[0] += 1
        node.order = counter[0]


def _format_tree(node: ParseNode, depth: int, lines: list[str]) -> None:
    indent = "  " * depth
    if node.expr is None:
        lines.append(f"{indent}{node.label}")
        return
    value = constant_value(node.expr)
    shown = "?" if value is None else ops.format_value(value)
    vtype = node.expr.vtype if node.expr.vtype is not None else "?"
    lines.append(f"{indent}#{node.order} {node.label}  [type={vtype}, val={shown}]")
    for child in node.children:
        _format_tree(child, depth + 1, lines)


def annotated_tree(expr: ast.Expr) -> list[str]:
    """The annotated parse tree of one expression (S-attributed: type and val).
    Parentheses the source did not need (as in `not (x > 0)`) are not reproduced,
    because the AST does not keep them."""
    tree = parse_tree(expr)
    _number_postorder(tree, [0])
    lines: list[str] = []
    _format_tree(tree, 1, lines)
    return lines


# --- L-attributed definition 1: the element type inherited by an initializer list ------

def array_initializer_steps(decl: ast.ArrayDecl) -> list[str]:
    """D -> T id [ size ] = [ L ]   with   L.inh = T.type ;  L -> L1 , E  with  L1.inh =
    L.inh and a check E.type <= L.inh. Steps in evaluation order (top-down, left to right)."""
    init = decl.init
    size_text = "" if decl.size is None else expression_text(decl.size)
    lines = [f"line {decl.line}: {decl.type_name} {decl.name}[{size_text}] = "
             f"[{', '.join(expression_text(e) for e in init.elements)}]",
             f"  (1) T.type = {decl.type_name}    (synthesized from the type keyword)",
             f"  (2) L.inh = T.type = {decl.type_name}    (inherited by the list)"]
    step = 3
    for number, element in enumerate(init.elements, start=1):
        element_type = _strip_implicit(element).vtype
        note = "widened to real" if element_type != element.vtype else "matches"
        lines.append(f"  ({step}) element {number}: L.inh = {decl.type_name}, "
                     f"E.type = {element_type} -> {note}")
        step += 1
    size = decl.symbol.array_size if decl.symbol is not None else None
    lines.append(f"  ({step}) D.size = {size} (from the declared size or the list length)")
    return lines


# --- L-attributed definition 2: break/continue labels inherited by loop bodies ----------

@dataclass
class _LabelState:
    counter: int = 0
    lines: list[str] = field(default_factory=list)


def _contains_jump(body: list[ast.Stmt]) -> bool:
    for s in body:
        if isinstance(s, (ast.Eject, ast.Skip)):
            return True
        if isinstance(s, ast.If):
            if any(_contains_jump(b.body) for b in s.branches):
                return True
            if s.else_body is not None and _contains_jump(s.else_body):
                return True
        if isinstance(s, ast.Aim) and any(_contains_jump(arm.body) for arm in s.arms):
            return True
    return False


_NEXT_TARGET = {ast.ForLoop: "the step", ast.WhileLoop: "the condition",
                ast.DoWhile: "the condition", ast.TimesLoop: "the counter"}
_LOOP_NAME = {ast.ForLoop: "orbit from", ast.WhileLoop: "orbit while",
              ast.DoWhile: "orbit ... again while", ast.TimesLoop: "orbit times"}


def _loop_labels(body: list[ast.Stmt], labels: tuple[str, str] | None, depth: int,
                 state: _LabelState) -> None:
    """Walk statements passing (break, next) down: the inherited attributes."""
    indent = "  " * depth
    for s in body:
        if type(s) in _LOOP_NAME:
            state.counter += 1
            mine = (f"B{state.counter}", f"N{state.counter}")
            state.lines.append(f"{indent}{_LOOP_NAME[type(s)]} (line {s.line}): "
                               f"body.break = {mine[0]}, body.next = {mine[1]} "
                               f"(next = {_NEXT_TARGET[type(s)]})")
            _loop_labels(s.body, mine, depth + 1, state)
        elif isinstance(s, (ast.Eject, ast.Skip)):
            word = "eject" if isinstance(s, ast.Eject) else "skip"
            target = "(no enclosing loop)" if labels is None else (
                labels[0] if word == "eject" else labels[1])
            state.lines.append(f"{indent}{word} (line {s.line}) -> goto {target}")
        elif isinstance(s, ast.If) and labels is not None and _contains_jump([s]):
            state.lines.append(f"{indent}if (line {s.line}): branches inherit "
                               f"break = {labels[0]}, next = {labels[1]}")
            for branch in s.branches:
                _loop_labels(branch.body, labels, depth + 1, state)
            if s.else_body is not None:
                _loop_labels(s.else_body, labels, depth + 1, state)
        elif isinstance(s, ast.Aim) and labels is not None and _contains_jump([s]):
            state.lines.append(f"{indent}aim (line {s.line}): arms inherit "
                               f"break = {labels[0]}, next = {labels[1]} (no fallthrough)")
            for arm in s.arms:
                _loop_labels(arm.body, labels, depth + 1, state)


def loop_label_steps(title: str, body: list[ast.Stmt]) -> list[str]:
    state = _LabelState()
    _loop_labels(body, None, 2, state)
    if not state.lines:
        return []
    return [f"  {title}"] + state.lines


# --- the --sdd section ------------------------------------------------------------------

def _units(program: ast.Program) -> list[tuple[str, list[ast.Stmt]]]:
    units: list[tuple[str, list[ast.Stmt]]] = []
    globals_ = [item for item in program.items if isinstance(item, (ast.VarDecl, ast.ArrayDecl))]
    if globals_:
        units.append(("globals", globals_))
    for item in program.items:
        if isinstance(item, ast.Mission):
            units.append((f"mission {item.name} (line {item.line})", item.body))
        elif isinstance(item, ast.Launch):
            units.append((f"launch (line {item.line})", item.body))
    return units


def _walk(body: list[ast.Stmt]) -> list[ast.Stmt]:
    """Every statement of a body, nested ones included, in source order."""
    result: list[ast.Stmt] = []
    for s in body:
        result.append(s)
        if isinstance(s, ast.If):
            for branch in s.branches:
                result += _walk(branch.body)
            if s.else_body is not None:
                result += _walk(s.else_body)
        elif isinstance(s, (ast.WhileLoop, ast.DoWhile, ast.ForLoop, ast.TimesLoop)):
            result += _walk(s.body)
        elif isinstance(s, ast.Aim):
            for arm in s.arms:
                result += _walk(arm.body)
    return result


def format_program_sdd(program: ast.Program) -> list[str]:
    lines = ["S-attributed definition: synthesized type and val, evaluated bottom-up",
             "(#k = evaluation order of the semantic rules, postorder)"]
    for title, body in _units(program):
        for s in _walk(body):
            if isinstance(s, ast.VarDecl) and s.init is not None:
                lines.append(f"  {title}, line {s.line}: {s.name} = {expression_text(s.init)}")
                lines += annotated_tree(s.init)
            elif isinstance(s, ast.Assign):
                lines.append(f"  {title}, line {s.line}: {expression_text(s.target)} {s.op} "
                             f"{expression_text(s.value)}")
                lines += annotated_tree(s.value)
    lines += ["", "L-attributed definition 1: element type inherited by array initializer lists"]
    for title, body in _units(program):
        for s in _walk(body):
            if isinstance(s, ast.ArrayDecl) and isinstance(s.init, ast.ArrayLit):
                lines += ["  " + line for line in array_initializer_steps(s)]
    lines += ["", "L-attributed definition 2: break (eject) and next (skip) labels inherited "
                  "by loop bodies"]
    for title, body in _units(program):
        lines += loop_label_steps(title, body)
    return lines
