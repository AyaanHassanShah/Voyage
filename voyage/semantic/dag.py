"""Directed acyclic graphs (DAGs) for expressions, built by value numbering (`--dag`).

PDF phase: Phase 4 (directed acyclic graphs).
Concept: the DAG of an expression and the value-number method for constructing it
(Dragon Book 6.1.1 and 6.1.2, Algorithm 6.3); the SDD with `new Node` / `new Leaf` and
its step list p1, p2, ... (Lecture 10).

Nodes live in an array; a hash table maps the signature (label, child numbers) of every
node built so far to its value number. Building a node first looks its signature up: if
an identical node exists it is returned instead, so a common subexpression such as
(b - c) in a + a * (b - c) + (b - c) * d becomes one node with two parents. Every call of
`Node` or `Leaf` is recorded as a step `pK = ...`, with `= pJ` when an existing node was
returned. Leaves are names (pointing to their symbol-table entry) and constants. Calls
are never shared, because two calls may return different values.
"""

from dataclasses import dataclass

from voyage.parser import ast
from voyage.parser.ast_printer import expression_text

# The lecture's SDD for building DAGs, extended to Voyage's other operators.
DAG_SDD_ROWS: list[tuple[str, str]] = [
    ("E → E1 + T", "E.node = new Node('+', E1.node, T.node)"),
    ("E → E1 - T", "E.node = new Node('-', E1.node, T.node)"),
    ("E → T", "E.node = T.node"),
    ("T → T1 * F", "T.node = new Node('*', T1.node, F.node)"),
    ("T → T1 / F", "T.node = new Node('/', T1.node, F.node)"),
    ("T → T1 % F", "T.node = new Node('%', T1.node, F.node)"),
    ("R → A1 relop A2", "R.node = new Node(relop, A1.node, A2.node)   (<, <=, >, >=, ==, !=)"),
    ("E → E1 and E2", "E.node = new Node('and', E1.node, E2.node)"),
    ("E → E1 or E2", "E.node = new Node('or', E1.node, E2.node)"),
    ("E → not E1", "E.node = new Node('not', E1.node)"),
    ("E → - E1", "E.node = new Node('uminus', E1.node)"),
    ("T → ( E )", "T.node = E.node"),
    ("T → id", "T.node = new Leaf(id, id.entry)"),
    ("T → num", "T.node = new Leaf(num, num.val)"),
]

_LEAF_KINDS = {ast.IntLit: "num", ast.RealLit: "num", ast.StrLit: "str", ast.ChrLit: "chr",
               ast.BitLit: "bool"}


@dataclass
class DagNode:
    number: int
    label: str                 # an operator, "id x", "const 5", "call f", "real()", ...
    children: tuple[int, ...]
    leaf_kind: str = ""        # leaves: "id", "num", "str", "chr" or "bool"
    leaf_value: str = ""       # leaves: the entry's name, or the constant as written
    entry: str = ""            # "[]" nodes: the array whose entry they point to

    @property
    def operator(self) -> str:
        """The operator as `Node(...)` shows it: '+', 'uminus', '[]', 'call f', ..."""
        if self.label.startswith("[] "):
            return "[]"
        return self.label


@dataclass
class DagStep:
    node: int                  # the value number returned
    reused: bool               # True: an identical node existed and was returned


class DagBuilder:
    def __init__(self) -> None:
        self.nodes: list[DagNode] = []
        self.steps: list[DagStep] = []
        self._signatures: dict[tuple[str, tuple[int, ...]], int] = {}

    def _node(self, label: str, children: tuple[int, ...], shareable: bool = True,
              leaf: tuple[str, str] = ("", ""), entry: str = "") -> int:
        signature = (label, children)
        if shareable and signature in self._signatures:
            existing = self._signatures[signature]
            self.steps.append(DagStep(existing, True))
            return existing
        number = len(self.nodes) + 1
        self.nodes.append(DagNode(number, label, children, leaf[0], leaf[1], entry))
        self.steps.append(DagStep(number, False))
        if shareable:
            self._signatures[signature] = number
        return number

    def build(self, expr: ast.Expr) -> int:
        """Add an expression to the DAG; return the value number of its root."""
        if type(expr) in _LEAF_KINDS:
            text = expression_text(expr)
            return self._node(f"const {text}", (), leaf=(_LEAF_KINDS[type(expr)], text))
        if isinstance(expr, ast.NameRef):
            return self._node(f"id {_name(expr)}", (), leaf=("id", _name(expr)))
        if isinstance(expr, ast.IndexRef):
            return self._node(f"[] {_name(expr)}", (self.build(expr.index),),
                              entry=_name(expr))
        if isinstance(expr, ast.Call):
            args = tuple(self.build(arg) for arg in expr.args)
            return self._node(f"call {expr.name}", args, shareable=False)
        if isinstance(expr, ast.Cast):
            return self._node(f"{expr.type_name}()", (self.build(expr.operand),))
        if isinstance(expr, ast.Unary):
            label = "not" if expr.op == "not" else "uminus"
            return self._node(label, (self.build(expr.operand),))
        if isinstance(expr, ast.Binary):
            return self._node(expr.op, (self.build(expr.left), self.build(expr.right)))
        if isinstance(expr, ast.InRange):
            children = (self.build(expr.value), self.build(expr.low), self.build(expr.high))
            return self._node("in", children)
        raise TypeError(f"no DAG for {type(expr).__name__}")

    def parent_counts(self) -> dict[int, int]:
        counts = {node.number: 0 for node in self.nodes}
        for node in self.nodes:
            for child in node.children:
                counts[child] += 1
        return counts

    def shared(self) -> list[DagNode]:
        """Nodes with two or more parents: the common subexpressions."""
        counts = self.parent_counts()
        return [node for node in self.nodes if counts[node.number] >= 2]

    # --- the lecture's two views ---------------------------------------------------------

    def first_steps(self) -> dict[int, int]:
        """For each value number, the step pK that created it."""
        first: dict[int, int] = {}
        for index, step in enumerate(self.steps, start=1):
            if not step.reused:
                first[step.node] = index
        return first

    def step_lines(self) -> list[str]:
        """`p1  = Leaf(id, entry-a)`, `p2  = Leaf(id, entry-a) = p1`, `p5  = Node('-', p3, p4)`."""
        first = self.first_steps()
        width = len(f"p{len(self.steps)}")
        lines = []
        for index, step in enumerate(self.steps, start=1):
            node = self.nodes[step.node - 1]
            if node.leaf_kind == "id":
                call = f"Leaf(id, entry-{node.leaf_value})"
            elif node.leaf_kind:
                call = f"Leaf({node.leaf_kind}, {node.leaf_value})"
            else:
                operands = [f"entry-{node.entry}"] if node.entry else []
                operands += [f"p{first[child]}" for child in node.children]
                call = f"Node('{node.operator}', {', '.join(operands)})"
            reused = f" = p{first[step.node]}" if step.reused else ""
            lines.append(f"{f'p{index}':<{width}} = {call}{reused}")
        return lines

    def array_rows(self) -> list[list[str]]:
        """The value-number array: number, operator or leaf kind, then the fields."""
        rows = []
        for node in self.nodes:
            if node.leaf_kind == "id":
                fields = ["", f"to entry for {node.leaf_value}"]
            elif node.leaf_kind:
                fields = [node.leaf_value, ""]
            else:
                fields = [f"to entry for {node.entry}"] if node.entry else []
                fields += [str(child) for child in node.children]
                fields += [""] * (2 - len(fields))
            kind = node.leaf_kind or node.operator
            rows.append([str(node.number), kind] + fields)
        return rows

    def array_lines(self) -> list[str]:
        """`1 | id  |   | to entry for i`, `3 | +   | 1 | 2` (columns padded)."""
        rows = self.array_rows()
        columns = max(len(row) for row in rows)
        rows = [row + [""] * (columns - len(row)) for row in rows]
        widths = [max(len(row[i]) for row in rows) for i in range(columns)]
        widths[-1] = 0   # the last field is not padded
        return [" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip()
                for row in rows]


def _name(expr: ast.NameRef | ast.IndexRef) -> str:
    # After checking, use the unique name so two different variables called x differ.
    if expr.symbol is not None and expr.symbol.ir_name:
        return expr.symbol.ir_name
    return expr.name


def format_dag(heading: str, expr: ast.Expr) -> list[str]:
    """One expression: the step list, the value-number array and its shared nodes."""
    builder = DagBuilder()
    builder.build(expr)
    counts = builder.parent_counts()
    lines = [heading, "  steps (Leaf and Node return an existing node when there is one):"]
    lines += [f"    {line}" for line in builder.step_lines()]
    lines.append("  value-number array:")
    lines += [f"    {line}" for line in builder.array_lines()]
    shared = builder.shared()
    if shared:
        lines.append("  common subexpressions: " + ", ".join(
            f"node {n.number} ({counts[n.number]} parents)" for n in shared))
    else:
        lines.append("  no common subexpressions")
    return lines


def _is_leaf(expr: ast.Expr) -> bool:
    return isinstance(expr, (ast.IntLit, ast.RealLit, ast.StrLit, ast.ChrLit, ast.BitLit,
                             ast.NameRef))


def expression_statements(body: list[ast.Stmt]) -> list[tuple[str, ast.Expr]]:
    """(heading, expression) for every non-trivial expression of a statement list, in
    source order, looking inside nested blocks."""
    found: list[tuple[str, ast.Expr]] = []

    def add(line: int, text: str, expr: ast.Expr | None) -> None:
        if expr is not None and not _is_leaf(expr) and not isinstance(expr, ast.ArrayLit):
            found.append((f"line {line}: {text}{expression_text(expr)}", expr))

    for s in body:
        if isinstance(s, ast.VarDecl):
            add(s.line, f"{s.name} = ", s.init)
        elif isinstance(s, ast.Assign):
            add(s.line, f"{expression_text(s.target)} {s.op} ", s.value)
        elif isinstance(s, ast.Beam):
            for item in s.items:
                add(s.line, "beam ", item)
        elif isinstance(s, ast.Land):
            add(s.line, "land ", s.value)
        elif isinstance(s, ast.If):
            for branch in s.branches:
                add(branch.line, "if ", branch.cond)
                found.extend(expression_statements(branch.body))
            if s.else_body is not None:
                found.extend(expression_statements(s.else_body))
        elif isinstance(s, (ast.WhileLoop, ast.DoWhile)):
            add(s.line, "while ", s.cond)
            found.extend(expression_statements(s.body))
        elif isinstance(s, (ast.ForLoop, ast.TimesLoop)):
            found.extend(expression_statements(s.body))
        elif isinstance(s, ast.Aim):
            for arm in s.arms:
                found.extend(expression_statements(arm.body))
    return found


def program_expressions(program: ast.Program) -> list[tuple[str, ast.Expr]]:
    """(heading, expression) for every non-trivial expression of the whole program,
    headed by where it is: `mission f, line 3: ...`, `launch, ...`, `global, ...`."""
    found: list[tuple[str, ast.Expr]] = []
    for item in program.items:
        if isinstance(item, ast.Mission):
            body, title = item.body, f"mission {item.name}"
        elif isinstance(item, ast.Launch):
            body, title = item.body, "launch"
        else:
            body, title = [item], "global"
        for heading, expr in expression_statements(body):
            found.append((f"{title}, {heading}", expr))
    return found


def format_program_dags(program: ast.Program) -> list[str]:
    """`--dag`: the DAG of every non-trivial expression in the program."""
    lines: list[str] = []
    for heading, expr in program_expressions(program):
        if lines:
            lines.append("")
        lines += format_dag(heading, expr)
    return lines or ["(no expressions with operators)"]
