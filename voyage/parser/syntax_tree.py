"""The syntax tree in the lecture style (`--ast`): assign, uminus, call, function, ...

PDF phase: Phase 4 (abstract syntax trees), as drawn in Lecture 11.
Concept: the syntax tree of the Dragon Book (2.5.1, 5.3.1) with the lecture's labels:
operators as interior nodes, bare identifiers and constants as leaves, and the "High
Level IR" shapes function / paramlist / body / declist / stmtlist and call / arglist.

`syntax_tree` turns the AST into plain `TreeNode`s (a label and children); nothing
else changes. A compound assignment is shown expanded (`x += 1` is `assign(x, +(x, 1))`),
implicit int-to-real casts are left out as in the source text, and each statement label
carries its Voyage keyword in parentheses: `while (orbit)`, `print (beam)`, ...
`format_syntax_tree` prints the tree with ├──, └── and │ guides.
"""

from dataclasses import dataclass, field

from voyage.parser import ast
from voyage.parser.ast_printer import expression_text


@dataclass
class TreeNode:
    label: str
    children: list["TreeNode"] = field(default_factory=list)
    line: int = 0
    col: int = 0
    kind: str = "struct"    # "struct", "stmt", "op" or "leaf" (for drawing styles)


def _node(label: str, children: list[TreeNode], at: ast.Node | None = None,
          kind: str = "struct") -> TreeNode:
    line, col = (at.line, at.col) if at is not None else (0, 0)
    return TreeNode(label, children, line, col, kind)


def _leaf(label: str, at: ast.Node | None = None) -> TreeNode:
    return _node(label, [], at, "leaf")


# --- expressions --------------------------------------------------------------------

def expression_tree(expr: ast.Expr) -> TreeNode:
    if isinstance(expr, (ast.IntLit, ast.RealLit, ast.StrLit, ast.ChrLit, ast.BitLit)):
        return _leaf(expression_text(expr), expr)
    if isinstance(expr, ast.NameRef):
        return _leaf(expr.name, expr)
    if isinstance(expr, ast.IndexRef):
        return _node("[]", [_leaf(expr.name, expr), expression_tree(expr.index)], expr, "op")
    if isinstance(expr, ast.Call):
        arglist = _node("arglist", [expression_tree(arg) for arg in expr.args], expr)
        return _node("call", [_leaf(f"ident {expr.name}", expr), arglist], expr, "op")
    if isinstance(expr, ast.Cast):
        if expr.implicit:
            return expression_tree(expr.operand)
        return _node(f"{expr.type_name}()", [expression_tree(expr.operand)], expr, "op")
    if isinstance(expr, ast.Unary):
        label = "uminus" if expr.op == "-" else expr.op
        return _node(label, [expression_tree(expr.operand)], expr, "op")
    if isinstance(expr, ast.Binary):
        return _node(expr.op, [expression_tree(expr.left), expression_tree(expr.right)],
                     expr, "op")
    if isinstance(expr, ast.InRange):
        children = [expression_tree(e) for e in (expr.value, expr.low, expr.high)]
        return _node("in", children, expr, "op")
    if isinstance(expr, ast.ArrayLit):
        return _node("arraylist", [expression_tree(e) for e in expr.elements], expr)
    raise TypeError(f"syntax_tree does not know {type(expr).__name__}")


# --- statements ---------------------------------------------------------------------

def _stmtlist(body: list[ast.Stmt]) -> TreeNode:
    return _node("stmtlist", [statement_tree(s) for s in body])


def _assign(s: ast.Assign) -> TreeNode:
    value = expression_tree(s.value)
    if s.op != "=":   # x += e is x = x + e
        value = _node(s.op[0], [expression_tree(s.target), value], s, "op")
    return _node("assign", [expression_tree(s.target), value], s, "stmt")


def _if(branches: list[ast.CondBranch], else_body: list[ast.Stmt] | None,
        keyword: str) -> TreeNode:
    """`if` with cond, then and else; an elif chain is an `if (elif)` in the else."""
    first = branches[0]
    children = [expression_tree(first.cond), _node("then", [statement_tree(s) for s in first.body])]
    if len(branches) > 1:
        children.append(_node("else", [_if(branches[1:], else_body, "if (elif)")]))
    elif else_body is not None:
        children.append(_node("else", [statement_tree(s) for s in else_body]))
    return _node(keyword, children, first, "stmt")


def _for(s: ast.ForLoop) -> TreeNode:
    step = _leaf("1") if s.step is None else expression_tree(s.step)
    children = [_leaf(s.var, s), _node("from", [expression_tree(s.start)]),
                _node("to", [expression_tree(s.stop)]), _node("by", [step]), _stmtlist(s.body)]
    return _node("for (orbit)", children, s, "stmt")


def _switch(s: ast.Aim) -> TreeNode:
    children = [expression_tree(s.subject)]
    for arm in s.arms:
        if arm.kind == "hit":
            label = "case " + ", ".join(expression_text(label) for label in arm.labels)
        else:
            label = "default (miss)"
        children.append(_node(label, [statement_tree(st) for st in arm.body], arm))
    return _node("switch (aim)", children, s, "stmt")


def _declaration(d: ast.VarDecl | ast.ArrayDecl) -> TreeNode:
    """`ident x : int` (with the initializer as its child, if any)."""
    if isinstance(d, ast.ArrayDecl):
        size = "" if d.size is None else expression_text(d.size)
        label = f"ident {d.name} : {d.type_name}[{size}]"
    else:
        label = f"ident {d.name} : {d.type_name}"
    children = [] if d.init is None else [expression_tree(d.init)]
    return _node(label, children, d, "stmt")


def statement_tree(s: ast.Stmt) -> TreeNode:
    if isinstance(s, (ast.VarDecl, ast.ArrayDecl)):
        return _declaration(s)
    if isinstance(s, ast.Assign):
        return _assign(s)
    if isinstance(s, ast.If):
        return _if(s.branches, s.else_body, "if")
    if isinstance(s, ast.WhileLoop):
        return _node("while (orbit)", [expression_tree(s.cond), _stmtlist(s.body)], s, "stmt")
    if isinstance(s, ast.DoWhile):
        return _node("do-while (orbit again)", [_stmtlist(s.body), expression_tree(s.cond)],
                     s, "stmt")
    if isinstance(s, ast.ForLoop):
        return _for(s)
    if isinstance(s, ast.TimesLoop):
        return _node("times (orbit)", [expression_tree(s.count), _stmtlist(s.body)], s, "stmt")
    if isinstance(s, ast.Aim):
        return _switch(s)
    return _simple_statement(s)


def _simple_statement(s: ast.Stmt) -> TreeNode:
    if isinstance(s, ast.Beam):
        return _node("print (beam)", [expression_tree(e) for e in s.items], s, "stmt")
    if isinstance(s, ast.Listen):
        return _node("read (listen)", [expression_tree(s.target)], s, "stmt")
    if isinstance(s, ast.Swap):
        return _node("swap", [expression_tree(s.left), expression_tree(s.right)], s, "stmt")
    if isinstance(s, ast.Eject):
        return _node("break (eject)", [], s, "stmt")
    if isinstance(s, ast.Skip):
        return _node("continue (skip)", [], s, "stmt")
    if isinstance(s, ast.Land):
        children = [] if s.value is None else [expression_tree(s.value)]
        return _node("return (land)", children, s, "stmt")
    if isinstance(s, ast.CallStmt):
        return expression_tree(s.call)
    raise TypeError(f"syntax_tree does not know {type(s).__name__}")


# --- program structure --------------------------------------------------------------

def _body(statements: list[ast.Stmt]) -> TreeNode:
    """`body` with `declist` (the declarations) and `stmtlist` (everything else)."""
    declarations = [s for s in statements if isinstance(s, (ast.VarDecl, ast.ArrayDecl))]
    others = [s for s in statements if not isinstance(s, (ast.VarDecl, ast.ArrayDecl))]
    return _node("body", [_node("declist", [_declaration(d) for d in declarations]),
                          _stmtlist(others)])


def _function(mission: ast.Mission) -> TreeNode:
    params = []
    for param in mission.params:
        suffix = "[]" if param.is_array else ""
        params.append(_leaf(f"ident {param.name} : {param.type_name}{suffix}", param))
    children = [_leaf(f"ident {mission.name}", mission), _node("paramlist", params),
                _body(mission.body)]
    return _node("function", children, mission)


def syntax_tree(node: ast.Node) -> TreeNode:
    """The lecture-style tree of a whole program, a statement or an expression."""
    if isinstance(node, ast.Program):
        return _node("program", [syntax_tree(item) for item in node.items], node)
    if isinstance(node, ast.Mission):
        return _function(node)
    if isinstance(node, ast.Launch):
        return _node("function launch", [_body(node.body)], node)
    if isinstance(node, ast.Expr):
        return expression_tree(node)
    return statement_tree(node)


def format_syntax_tree(root: TreeNode) -> list[str]:
    """The tree with guides: `├── ` for a child with later siblings, `└── ` for the last
    child, and `│   ` or four spaces to continue the lines of the levels above."""
    lines = [root.label]

    def emit(node: TreeNode, prefix: str) -> None:
        for index, child in enumerate(node.children):
            last = index == len(node.children) - 1
            lines.append(prefix + ("└── " if last else "├── ") + child.label)
            emit(child, prefix + ("    " if last else "│   "))

    emit(root, "")
    return lines
