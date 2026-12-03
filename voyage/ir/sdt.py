"""`--sdt`: the translation of each statement into TAC, shown with E.place and E.code.

PDF phase: Phase 5 (syntax-directed translation into three-address code).
Concept: the translation scheme with the attributes `place` and `code` (Lecture 11),
evaluated bottom-up on an annotated syntax tree; the control-flow attributes E.true,
E.false, S.begin and S.next (Lecture 12).

Each assignment, initialized declaration, call statement and `land` is translated on its
own by the real generator (temporaries and labels from T1 and L1), which records for
every expression node the instructions it produced and its place. From that record the
annotated tree is built: every interior E node, numbered ①②③ in post-order, shows
E.place and E.code; parentheses come back as `E -> ( E1 )` nodes; the root shows S.code.
The steps list the nodes in the same order with the rule that fired (`lookup`,
`newtemp()`, `gen(...)`). Control statements show the label attributes their rules
assigned, next to the code.
"""

from dataclasses import dataclass, field

from voyage.ir.gen import TACGenerator
from voyage.ir.gen_expr import ValueRecord
from voyage.ir.lecture_tac import instructions, listing_lines
from voyage.ir.tac import Operand, Quad
from voyage.parser import ast
from voyage.parser.ast_printer import expression_text, operand_parentheses
from voyage.parser.syntax_tree import TreeNode, format_syntax_tree

CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
CONTROL = (ast.If, ast.WhileLoop, ast.DoWhile, ast.ForLoop, ast.TimesLoop, ast.Aim)


@dataclass
class SdtNode:
    label: str                       # "E", "S", "D", or a terminal: "-", "id.b", "num.5"
    place: str = ""
    code: str = ""
    production: str = ""
    action: str = ""
    note: str = ""                   # "(parentheses)"
    number: int = 0                  # ①②③... for interior E nodes (0: none)
    children: list["SdtNode"] = field(default_factory=list)

    @property
    def is_terminal(self) -> bool:
        return self.production == ""

    @property
    def is_leaf_e(self) -> bool:
        return not self.is_terminal and all(child.is_terminal for child in self.children) \
            and len(self.children) == 1


@dataclass
class SdtItem:
    heading: str
    kind: str                        # "expression" or "control"
    tree: SdtNode | None = None
    steps: list[str] = field(default_factory=list)
    result: str = ""
    attributes: list[str] = field(default_factory=list)
    code: list[str] = field(default_factory=list)


def _terminal(text: str) -> SdtNode:
    return SdtNode(text)


def _texts(quads: list[Quad]) -> list[str]:
    """The lecture texts of some instructions (labels as `L1:`)."""
    return [f"{i.result}:" if i.is_label else i.text for i in instructions(quads)]


class TreeBuilder:
    """Builds the annotated tree of one statement from the generator's records."""

    def __init__(self, generator: TACGenerator) -> None:
        self.quads = generator.quads
        self.records: dict[int, ValueRecord] = {id(r.expr): r for r in generator.values}

    def code(self, start: int, end: int) -> str:
        return " ; ".join(_texts(self.quads[start:end]))

    def own_action(self, start: int, end: int, children: list[ValueRecord],
                   prefix: list[str]) -> str:
        """newtemp() for every temporary this node defines, then gen(...) for each of its
        own instructions (those not produced by its children)."""
        inside = set()
        for child in children:
            inside.update(range(child.start, child.end))
        own = [self.quads[i] for i in range(start, end) if i not in inside]
        temps: list[str] = []
        for quad in own:
            if quad.result is not None and quad.result.kind == "temp" \
                    and quad.result.text not in temps:
                temps.append(quad.result.text)
        parts = prefix + [f"newtemp() → {t}" for t in temps]
        parts += [f"gen({text})" for text in _texts(own)]
        return ", ".join(parts)

    def expression(self, expr: ast.Expr) -> SdtNode:
        record = self.records.get(id(expr))
        if record is None and not isinstance(expr, (ast.Binary, ast.Unary, ast.InRange)):
            # A bit literal used as a condition: translated as a jump, it has no place.
            text = expression_text(expr)
            return SdtNode("E", text, "", "E → literal", "jumping code: goto E.true or E.false",
                           children=[_terminal(f"literal.{text}")])
        if record is None:
            return self._jumping(expr)
        place = record.place.text
        if isinstance(expr, (ast.IntLit, ast.RealLit)):
            return SdtNode("E", place, "", "E → num", f'E.place = {place}, E.code = ""',
                           children=[_terminal(f"num.{place}")])
        if isinstance(expr, (ast.StrLit, ast.ChrLit, ast.BitLit)):
            return SdtNode("E", place, "", "E → literal", f'E.place = {place}, E.code = ""',
                           children=[_terminal(f"literal.{place}")])
        if isinstance(expr, ast.NameRef):
            return SdtNode("E", place, "", "E → id",
                           f'lookup({expr.name}) → found, E.place = {place}, E.code = ""',
                           children=[_terminal(f"id.{expr.name}")])
        operands, production, terminals = self._shape(expr)
        children_records = [self.records[id(o)] for o in operands if id(o) in self.records]
        wrapped = operand_parentheses(expr) or [False] * len(operands)
        operand_nodes = [self._maybe_parenthesized(o, w) for o, w in zip(operands, wrapped)]
        children = self._interleave(expr, terminals, operand_nodes)
        action = self.own_action(record.start, record.end, children_records, [])
        if not action:
            action = f"E.place = {place}"
        return SdtNode("E", place, self.code(record.start, record.end), production, action,
                       children=children)

    def _jumping(self, expr: ast.Expr) -> SdtNode:
        """A condition inside `and`/`or`/`not` of a boolean value: it is translated into
        jumps to E.true and E.false (Lecture 12), so it has no E.place of its own."""
        operands, production, terminals = self._shape(expr)
        wrapped = operand_parentheses(expr) or [False] * len(operands)
        nodes = [self._maybe_parenthesized(o, w) for o, w in zip(operands, wrapped)]
        return SdtNode("E", "–", "", production, "jumping code: E.true / E.false labels",
                       children=self._interleave(expr, terminals, nodes))

    def _maybe_parenthesized(self, expr: ast.Expr, wrapped: bool) -> SdtNode:
        node = self.expression(expr)
        if not wrapped:
            return node
        return SdtNode("E", node.place, node.code, "E → ( E1 )", f"E.place = {node.place}",
                       "(parentheses)", children=[node])

    @staticmethod
    def _shape(expr: ast.Expr) -> tuple[list[ast.Expr], str, list[str]]:
        """(operands, production, terminal symbols) of an interior expression node."""
        if isinstance(expr, ast.Binary):
            return [expr.left, expr.right], f"E → E1 {expr.op} E2", [expr.op]
        if isinstance(expr, ast.Unary):
            return [expr.operand], f"E → {expr.op} E1", [expr.op]
        if isinstance(expr, ast.Cast):
            implicit = " (implicit)" if expr.implicit else ""
            return [expr.operand], f"E → {expr.type_name}( E1 ){implicit}", [expr.type_name]
        if isinstance(expr, ast.IndexRef):
            return [expr.index], "E → id [ E1 ]", [f"id.{expr.name}"]
        if isinstance(expr, ast.Call):
            return list(expr.args), "E → id ( args )", [f"id.{expr.name}"]
        if isinstance(expr, ast.InRange):
            return [expr.value, expr.low, expr.high], "E → E1 in E2 to E3", ["in", "to"]
        raise TypeError(f"no SDT node for {type(expr).__name__}")

    @staticmethod
    def _interleave(expr: ast.Expr, terminals: list[str], nodes: list[SdtNode]) -> list[SdtNode]:
        """Children in source order: E1 op E2, op E1, id [ E1 ], E1 in E2 to E3, ..."""
        if isinstance(expr, ast.Binary):
            return [nodes[0], _terminal(terminals[0]), nodes[1]]
        if isinstance(expr, ast.InRange):
            return [nodes[0], _terminal("in"), nodes[1], _terminal("to"), nodes[2]]
        return [_terminal(terminals[0])] + nodes


def _number(node: SdtNode, counter: list[int]) -> None:
    """Number the interior E nodes in post-order: ①, ②, ③, ..."""
    for child in node.children:
        _number(child, counter)
    if node.label == "E" and not node.is_leaf_e:
        counter.append(len(counter) + 1)
        node.number = counter[-1]


def _steps(node: SdtNode, found: list[SdtNode]) -> list[SdtNode]:
    for child in node.children:
        _steps(child, found)
    if not node.is_terminal:
        found.append(node)
    return found


def step_lines(root: SdtNode) -> list[str]:
    nodes = _steps(root, [])
    width = len(str(len(nodes)))   # right-align the numbers so the columns line up
    lines = [f"Step {n:>{width}}: {node.production:<11} {node.action}"
             for n, node in enumerate(nodes, 1)]
    return lines + [f"Result: {root.code}"]


def node_label(node: SdtNode) -> str:
    """How a node is printed in the annotated tree."""
    if node.is_terminal:
        return node.label
    if node.label in ("S", "D"):
        return f'{node.label}  {node.label}.code = "{node.code}"'
    mark = f" {CIRCLED[node.number - 1]}" if 0 < node.number <= len(CIRCLED) else \
        (f" ({node.number})" if node.number else "")
    note = f"   {node.note}" if node.note else ""
    return f'E{mark}  E.place = {node.place}   E.code = "{node.code}"{note}'


def to_tree(node: SdtNode) -> TreeNode:
    return TreeNode(node_label(node), [to_tree(child) for child in node.children])


# --- statements ---------------------------------------------------------------------------

def _generate(statement: ast.Stmt, in_loop: bool) -> TACGenerator:
    """Translate one statement on its own (temporaries and labels from T1 and L1)."""
    generator = TACGenerator()
    generator.start_function()
    if in_loop:   # eject/skip in a nested statement jump to the enclosing loop's labels
        generator.loops.append((Operand("label", "S.next"), Operand("label", "S.continue")))
    generator.statement(statement)
    return generator


def _statement_root(s: ast.Stmt, builder: TreeBuilder) -> tuple[SdtNode, str]:
    """The root node (S or D) of an expression statement, and the statement's text."""
    total = len(builder.quads)
    everything = builder.code(0, total)
    if isinstance(s, ast.VarDecl):
        value = builder.expression(s.init)
        action = builder.own_action(0, total, [builder.records[id(s.init)]], [f"insert({s.name})"])
        root = SdtNode("D", "", everything, "D → type id = E", action,
                       children=[_terminal(f"type.{s.type_name}"), _terminal(f"id.{s.name}"),
                                 _terminal("="), value])
        return root, f"{s.type_name} {s.name} = {expression_text(s.init)}"
    if isinstance(s, ast.Assign):
        value = builder.expression(s.value)
        used = [builder.records[id(s.value)]]
        target: list[SdtNode] = [_terminal(f"id.{s.target.name}")]
        production = "S → id = E" if s.op == "=" else f"S → id {s.op} E"
        if isinstance(s.target, ast.IndexRef):
            target = [_terminal(f"id.{s.target.name}"), _terminal("["),
                      builder.expression(s.target.index), _terminal("]")]
            used.append(builder.records[id(s.target.index)])
            production = f"S → id [ E1 ] {s.op} E"
        action = builder.own_action(0, total, used, [f"lookup({s.target.name}) → found"])
        root = SdtNode("S", "", everything, production, action,
                       children=target + [_terminal(s.op), value])
        return root, f"{expression_text(s.target)} {s.op} {expression_text(s.value)}"
    if isinstance(s, ast.Land):
        value = builder.expression(s.value)
        action = builder.own_action(0, total, [builder.records[id(s.value)]], [])
        root = SdtNode("S", "", everything, "S → return E", action,
                       children=[_terminal("return"), value])
        return root, f"land {expression_text(s.value)}"
    call = s.call
    args = [builder.expression(arg) for arg in call.args]
    action = builder.own_action(0, total, [builder.records[id(a)] for a in call.args],
                                [f"lookup({call.name}) → found"])
    root = SdtNode("S", "", everything, "S → id ( args )", action,
                   children=[_terminal(f"id.{call.name}"), _terminal("(")] + args
                   + [_terminal(")")])
    return root, expression_text(call)


def expression_item(s: ast.Stmt, in_loop: bool = False) -> SdtItem:
    builder = TreeBuilder(_generate(s, in_loop))
    root, text = _statement_root(s, builder)
    _number(root, [])
    return SdtItem(f"line {s.line}: {text}", "expression", root, step_lines(root), root.code)


def control_item(s: ast.Stmt, in_loop: bool) -> SdtItem:
    generator = _generate(s, in_loop)
    lines = {b.line for b in s.branches} if isinstance(s, ast.If) else {s.line}
    records = sorted((r for r in generator.controls
                      if any(r.heading.endswith(f"(line {line})") for line in lines)),
                     key=lambda r: r.start)
    attributes = [f"{r.heading}: {', '.join(r.attributes)}" for r in records]
    heading = records[0].heading if records else f"line {s.line}"
    code = listing_lines(instructions(generator.quads))
    return SdtItem(f"line {s.line}: {heading}", "control", attributes=attributes, code=code)


def _is_expression_statement(s: ast.Stmt) -> bool:
    if isinstance(s, ast.VarDecl):
        return s.init is not None
    if isinstance(s, ast.Land):
        return s.value is not None
    return isinstance(s, (ast.Assign, ast.CallStmt))


def _nested_bodies(s: ast.Stmt) -> list[list[ast.Stmt]]:
    if isinstance(s, ast.If):
        bodies = [branch.body for branch in s.branches]
        return bodies + ([s.else_body] if s.else_body is not None else [])
    if isinstance(s, ast.Aim):
        return [arm.body for arm in s.arms]
    if isinstance(s, (ast.WhileLoop, ast.DoWhile, ast.ForLoop, ast.TimesLoop)):
        return [s.body]
    return []


def statement_items(body: list[ast.Stmt], in_loop: bool = False) -> list[SdtItem]:
    """SDT items for a statement list, in source order, nested statements included."""
    items: list[SdtItem] = []
    for s in body:
        if _is_expression_statement(s):
            items.append(expression_item(s, in_loop))
        elif isinstance(s, CONTROL):
            items.append(control_item(s, in_loop))
            loop = in_loop or not isinstance(s, (ast.If, ast.Aim))
            for nested in _nested_bodies(s):
                items += statement_items(nested, loop)
    return items


def program_items(program: ast.Program) -> list[tuple[str, list[SdtItem]]]:
    """(title, items) for the global initialization and every function."""
    groups: list[tuple[str, list[SdtItem]]] = []
    globals_ = [i for i in program.items if isinstance(i, ast.VarDecl) and i.init is not None]
    if globals_:
        groups.append(("global:", statement_items(globals_)))
    for item in program.items:
        if isinstance(item, ast.Mission):
            groups.append((f"function {item.symbol.ir_name}:", statement_items(item.body)))
        elif isinstance(item, ast.Launch):
            groups.append(("function launch:", statement_items(item.body)))
    return groups


def format_item(item: SdtItem) -> list[str]:
    lines = [item.heading]
    if item.kind == "expression":
        lines.append("  annotated syntax tree (interior nodes numbered in post-order):")
        lines += [f"    {line}" for line in format_syntax_tree(to_tree(item.tree))]
        lines.append("  steps:")
        lines += [f"    {line}" for line in item.steps]
    else:
        lines.append("  attributes:")
        lines += [f"    {attribute}" for attribute in item.attributes]
        lines.append("  code:")
        lines += [f"    {line}" for line in item.code]
    return lines


def format_program_sdt(program: ast.Program) -> list[str]:
    """`--sdt`: every function's statements with their translation."""
    lines: list[str] = []
    for title, items in program_items(program):
        if lines:
            lines.append("")
        lines.append(title)
        if not items:
            lines.append("  (no assignments or control statements)")
        for item in items:
            lines += [""] + format_item(item)
    return lines
