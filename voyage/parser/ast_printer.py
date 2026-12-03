"""Prints the AST as an indented tree for `--ast`.

PDF phase: Phase 4 (abstract syntax trees).
Concept: a preorder walk of the syntax tree (Dragon Book 2.3.4, tree traversals).

Each node prints one line, `Label @line:col`, followed by its children indented by two
spaces. Children that play a named role (the condition of a loop, the body of a branch)
are grouped under a role line such as `cond:` or `body:` so the tree reads like the
source. Lists are printed in source order, so the output is deterministic.
"""

from dataclasses import dataclass

from voyage.parser import ast


@dataclass
class Group:
    """A labelled list of child nodes, e.g. `body:` followed by the statements."""

    label: str
    nodes: list


def _describe(node: ast.Node) -> tuple[str, list]:
    """The label of a node and its children (nodes and Groups) in printing order."""
    if isinstance(node, ast.Program):
        return "Program", list(node.items)
    if isinstance(node, ast.Launch):
        return "Launch", list(node.body)
    if isinstance(node, ast.Mission):
        label = f"Mission {node.name}"
        if node.result_type is not None:
            label += f" -> {node.result_type}"
        return label, list(node.params) + [Group("body", node.body)]
    if isinstance(node, ast.Param):
        suffix = "[]" if node.is_array else ""
        return f"Param {node.type_name} {node.name}{suffix}", []
    if isinstance(node, ast.VarDecl):
        children = [] if node.init is None else [node.init]
        return f"VarDecl {node.type_name} {node.name}", children
    if isinstance(node, ast.ArrayDecl):
        children = []
        if node.size is not None:
            children.append(Group("size", [node.size]))
        if node.init is not None:
            children.append(Group("init", [node.init]))
        return f"ArrayDecl {node.type_name} {node.name}[]", children
    return _describe_statement(node)


def _describe_statement(node: ast.Node) -> tuple[str, list]:
    if isinstance(node, ast.Assign):
        return f"Assign {node.op}", [node.target, node.value]
    if isinstance(node, ast.If):
        children: list = list(node.branches)
        if node.else_body is not None:
            children.append(Group("else", node.else_body))
        return "If", children
    if isinstance(node, ast.CondBranch):
        return "Branch", [Group("cond", [node.cond]), Group("then", node.body)]
    if isinstance(node, ast.WhileLoop):
        return "While", [Group("cond", [node.cond]), Group("body", node.body)]
    if isinstance(node, ast.ForLoop):
        children = [Group("from", [node.start]), Group("to", [node.stop])]
        if node.step is not None:
            children.append(Group("by", [node.step]))
        children.append(Group("body", node.body))
        return f"For {node.var}", children
    if isinstance(node, ast.TimesLoop):
        return "Times", [Group("count", [node.count]), Group("body", node.body)]
    if isinstance(node, ast.DoWhile):
        return "DoWhile", [Group("body", node.body), Group("while", [node.cond])]
    if isinstance(node, ast.Aim):
        return "Aim", [Group("subject", [node.subject])] + list(node.arms)
    if isinstance(node, ast.AimArm):
        if node.kind == "hit":
            return "Hit", [Group("labels", node.labels), Group("body", node.body)]
        return "Miss", [Group("body", node.body)]
    if isinstance(node, ast.Eject):
        return "Eject", []
    if isinstance(node, ast.Skip):
        return "Skip", []
    if isinstance(node, ast.Swap):
        return "Swap", [node.left, node.right]
    if isinstance(node, ast.Beam):
        return "Beam", list(node.items)
    if isinstance(node, ast.Listen):
        return "Listen", [node.target]
    if isinstance(node, ast.Land):
        return "Land", [] if node.value is None else [node.value]
    if isinstance(node, ast.CallStmt):
        return "CallStmt", [node.call]
    return _describe_expression(node)


def _describe_expression(node: ast.Node) -> tuple[str, list]:
    if isinstance(node, ast.IntLit):
        return f"Int {node.value}", []
    if isinstance(node, ast.RealLit):
        return f"Real {node.value!r}", []
    if isinstance(node, ast.StrLit):
        return f"Str {node.value!r}", []
    if isinstance(node, ast.ChrLit):
        return f"Chr {node.value!r}", []
    if isinstance(node, ast.BitLit):
        return f"Bit {'on' if node.value else 'off'}", []
    if isinstance(node, ast.NameRef):
        return f"Name {node.name}", []
    if isinstance(node, ast.IndexRef):
        return f"Index {node.name}", [node.index]
    if isinstance(node, ast.Call):
        return f"Call {node.name}", list(node.args)
    if isinstance(node, ast.Cast):
        return f"Cast {node.type_name}", [node.operand]
    if isinstance(node, ast.Unary):
        return f"Unary {node.op}", [node.operand]
    if isinstance(node, ast.Binary):
        return f"Binary {node.op}", [node.left, node.right]
    if isinstance(node, ast.InRange):
        return "InRange", [node.value, node.low, node.high]
    if isinstance(node, ast.ArrayLit):
        return "ArrayLit", list(node.elements)
    raise TypeError(f"ast_printer does not know {type(node).__name__}")


def describe_node(node: ast.Node) -> tuple[str, list]:
    """A node's label and its children (nodes and Groups), exactly as `--ast` prints
    them; the browser interface draws the same tree from this."""
    return _describe(node)


def _emit(node: ast.Node, depth: int, lines: list[str]) -> None:
    label, children = _describe(node)
    lines.append(f"{'  ' * depth}{label} @{node.line}:{node.col}")
    for child in children:
        if isinstance(child, Group):
            lines.append(f"{'  ' * (depth + 1)}{child.label}:")
            for grandchild in child.nodes:
                _emit(grandchild, depth + 2, lines)
        else:
            _emit(child, depth + 1, lines)


def format_ast(node: ast.Node) -> list[str]:
    """The `--ast` lines for a tree (usually a whole Program)."""
    lines: list[str] = []
    _emit(node, 0, lines)
    return lines


# --- expressions back to Voyage text (used by --dag and --sdd headings) ---------------

_PRECEDENCE = {"or": 1, "and": 2, "==": 4, "!=": 4, "<": 5, ">": 5, "<=": 5, ">=": 5,
               "+": 6, "-": 6, "*": 7, "/": 7, "%": 7}
_NON_ASSOCIATIVE = {"==", "!=", "<", ">", "<=", ">="}


def _precedence(expr: ast.Expr) -> int:
    """Higher binds tighter (SPEC section 5, numbered the other way round)."""
    if isinstance(expr, ast.Binary):
        return _PRECEDENCE[expr.op]
    if isinstance(expr, ast.InRange):
        return 5
    if isinstance(expr, ast.Unary):
        return 3 if expr.op == "not" else 8
    if isinstance(expr, ast.Cast) and expr.implicit:
        return _precedence(expr.operand)
    return 9


def operand_parentheses(expr: ast.Expr) -> list[bool]:
    """For each operand of a unary, binary or `in` expression: is it written in
    parentheses? (The same rule as `expression_text`; the SDT trees show `E -> ( E1 )`.)"""
    if isinstance(expr, ast.Unary):
        return [_precedence(expr.operand) < (3 if expr.op == "not" else 8)]
    if isinstance(expr, ast.Binary):
        level = _PRECEDENCE[expr.op]
        left_minimum = level + 1 if expr.op in _NON_ASSOCIATIVE else level
        return [_precedence(expr.left) < left_minimum, _precedence(expr.right) < level + 1]
    if isinstance(expr, ast.InRange):
        return [_precedence(e) < 6 for e in (expr.value, expr.low, expr.high)]
    return []


def _wrapped(expr: ast.Expr, minimum: int) -> str:
    text = expression_text(expr)
    if _precedence(expr) < minimum:
        return f"({text})"
    return text


def _escape(text: str, quote: str) -> str:
    return (text.replace("\\", "\\\\").replace(quote, "\\" + quote)
            .replace("\n", "\\n").replace("\t", "\\t"))


def expression_text(expr: ast.Expr) -> str:
    """Voyage source text for an expression, with parentheses only where needed.
    Implicit casts inserted by the checker are not shown."""
    if isinstance(expr, ast.IntLit):
        return str(expr.value)
    if isinstance(expr, ast.RealLit):
        return repr(expr.value)
    if isinstance(expr, ast.StrLit):
        return "'" + _escape(expr.value, "'") + "'"
    if isinstance(expr, ast.ChrLit):
        return "`" + _escape(expr.value, "`") + "`"
    if isinstance(expr, ast.BitLit):
        return "on" if expr.value else "off"
    if isinstance(expr, ast.NameRef):
        return expr.name
    if isinstance(expr, ast.IndexRef):
        return f"{expr.name}[{expression_text(expr.index)}]"
    if isinstance(expr, ast.Call):
        return f"{expr.name}({', '.join(expression_text(a) for a in expr.args)})"
    if isinstance(expr, ast.Cast):
        if expr.implicit:
            return expression_text(expr.operand)
        return f"{expr.type_name}({expression_text(expr.operand)})"
    if isinstance(expr, ast.Unary):
        if expr.op == "not":
            return "not " + _wrapped(expr.operand, 3)
        operand = _wrapped(expr.operand, 8)
        # "--x" would start a comment, so keep a space between two minus signs.
        return "- " + operand if operand.startswith("-") else "-" + operand
    if isinstance(expr, ast.Binary):
        level = _PRECEDENCE[expr.op]
        left_minimum = level + 1 if expr.op in _NON_ASSOCIATIVE else level
        return (f"{_wrapped(expr.left, left_minimum)} {expr.op} "
                f"{_wrapped(expr.right, level + 1)}")
    if isinstance(expr, ast.InRange):
        return (f"{_wrapped(expr.value, 6)} in {_wrapped(expr.low, 6)} to "
                f"{_wrapped(expr.high, 6)}")
    raise TypeError(f"expression_text does not know {type(expr).__name__}")


def statement_text(s: ast.Node) -> str:
    """A one-line description of a statement for the `%` comments of the target code:
    the source text for simple statements (`s += a[i]`, `beam x`), and the lecture's
    C-like form for control statements (`while (x < limit)`, `if (age < 0)`)."""
    if isinstance(s, ast.VarDecl):
        init = "" if s.init is None else f" = {expression_text(s.init)}"
        return f"{s.type_name} {s.name}{init}"
    if isinstance(s, ast.ArrayDecl):
        size = "" if s.size is None else expression_text(s.size)
        init = ""
        if isinstance(s.init, ast.ArrayLit):
            init = " = [" + ", ".join(expression_text(e) for e in s.init.elements) + "]"
        return f"{s.type_name} {s.name}[{size}]{init}"
    if isinstance(s, ast.Assign):
        return f"{expression_text(s.target)} {s.op} {expression_text(s.value)}"
    if isinstance(s, ast.If):
        return f"if ({expression_text(s.branches[0].cond)})"
    if isinstance(s, ast.WhileLoop):
        return f"while ({expression_text(s.cond)})"
    if isinstance(s, ast.DoWhile):
        return "do"   # the test is marked `while (c)` separately (gen.py, do_while)
    if isinstance(s, ast.ForLoop):
        step = "" if s.step is None else f" by {expression_text(s.step)}"
        return f"for ({s.var} = {expression_text(s.start)} to {expression_text(s.stop)}{step})"
    if isinstance(s, ast.TimesLoop):
        return f"times ({expression_text(s.count)})"
    if isinstance(s, ast.Aim):
        return f"switch ({expression_text(s.subject)})"
    return _simple_statement_text(s)


def _simple_statement_text(s: ast.Node) -> str:
    if isinstance(s, ast.Beam):
        return " ".join(["beam", ", ".join(expression_text(e) for e in s.items)]).rstrip()
    if isinstance(s, ast.Listen):
        return f"listen {expression_text(s.target)}"
    if isinstance(s, ast.Land):
        return "land" if s.value is None else f"land {expression_text(s.value)}"
    if isinstance(s, ast.Swap):
        return f"swap {expression_text(s.left)}, {expression_text(s.right)}"
    if isinstance(s, ast.Eject):
        return "eject"
    if isinstance(s, ast.Skip):
        return "skip"
    if isinstance(s, ast.CallStmt):
        return expression_text(s.call)
    raise TypeError(f"statement_text does not know {type(s).__name__}")
