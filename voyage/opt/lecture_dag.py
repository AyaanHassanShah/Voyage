"""The DAG of a basic block as Lecture 13 draws it (Step 1 of `--opt`, chapter 6).

PDF phase: Phase 6 (DAG representation of basic blocks).
Concept: the DAG of a basic block (Dragon Book 8.5.1; Lecture 13): leaves are identifiers
and constants, a name's value at block entry written with subscript 0 (`i₀`); interior
nodes are operators; every node carries the sequence of identifiers attached to it.

The block's statements are read in order. An *expression statement* `x = y op z` (also
`x = a[i]`, a relation, a store) finds or creates the node (op, children) and attaches
x to it; a *unary expression* `x = op y` does the same with one child; a *copy
statement* `x = y` only attaches x to y's node. When x is attached to a new node, the
node it leaves shows the old value as `x₀`. A conditional jump is a node for its
relation, labelled with the target statement number `(12)`. Calls and reads make a node
of their own (their value is unknown); output, `param`, bound checks and jumps make none.
"""

from dataclasses import dataclass, field

from voyage.ir.tac import ARITHMETIC, CASTS, RELATIONAL, Operand
from voyage.opt.control_flow import Statement

SUBSCRIPT_ZERO = "₀"
UNARY = {"neg": "uminus", "not": "not", "size": "size"}
BIT_TESTS = {"iftrue": "if", "iffalse": "ifFalse"}   # `If x goto` / `IfFalse x goto`


@dataclass
class LectureNode:
    number: int
    op: str                     # "leaf", an operator symbol, "[]", "uminus", "call f", ...
    text: str                   # a leaf's name or constant (`i₀`, `4`); else the operator
    children: list[int] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


class LectureDag:
    def __init__(self, statements: list[Statement]) -> None:
        self.nodes: list[LectureNode] = []
        self.current: dict[str, int] = {}           # name -> node holding its value now
        self.signatures: dict[tuple, int] = {}
        # Names assigned in the block: their leaves show the entry value as `x₀`. (A store
        # `a[i] = x` changes an element, not the name `a`.)
        self.defined = {s.quad.result.text for s in statements
                        if s.quad.result is not None and s.quad.result.is_variable
                        and s.quad.op != "store"}

    def _new(self, op: str, text: str, children: list[int]) -> int:
        node = LectureNode(len(self.nodes) + 1, op, text, children)
        self.nodes.append(node)
        return node.number

    def leaf(self, operand: Operand) -> int:
        """The node of an operand's current value (a new leaf the first time)."""
        name = operand.text
        if operand.is_variable and name in self.current:
            return self.current[name]
        key = ("leaf", name)
        if key not in self.signatures:
            shown = name + SUBSCRIPT_ZERO if name in self.defined else name
            self.signatures[key] = self._new("leaf", shown, [])
        number = self.signatures[key]
        if operand.is_variable:
            self.current[name] = number
        return number

    def attach(self, name: str, number: int, note: str) -> None:
        """Attach `name` to a node; the node it leaves keeps `name₀` (the old value)."""
        old = self.current.get(name)
        if old is not None and old != number and name in self.nodes[old - 1].labels:
            old_node = self.nodes[old - 1]
            old_node.labels[old_node.labels.index(name)] = name + SUBSCRIPT_ZERO
            old_node.notes.append(f"{name} later moved away")
        node = self.nodes[number - 1]
        node.labels.append(name)
        if note and note not in node.notes:
            node.notes.append(note)
        self.current[name] = number

    def operation(self, op: str, operands: list[Operand], statement_type: str) -> tuple[int, bool]:
        """(node, created) for `op` over the operands' current values."""
        children = [self.leaf(operand) for operand in operands]
        key = (op, tuple(children))
        if key in self.signatures:
            return self.signatures[key], False
        number = self._new(op, op, children)
        self.signatures[key] = number
        self.nodes[number - 1].notes.append(statement_type)
        return number, True

    def assign(self, target: Operand, op: str, operands: list[Operand], statement_type: str) -> None:
        number, created = self.operation(op, operands, statement_type)
        note = "" if created else f"{statement_type} adds {target.text}"
        self.attach(target.text, number, note)

    def add(self, statement: Statement, seen: set[int]) -> None:
        quad = statement.quad
        if id(quad) in seen:          # `print x` is two statements of one instruction
            return
        seen.add(id(quad))
        op, a, b, r = quad.op, quad.arg1, quad.arg2, quad.result
        if op == "copy":
            # A copy only attaches the name: to a leaf ("copy statement") or to the node
            # that computed the value ("copy statement adds x").
            source = self.leaf(a)
            is_leaf = self.nodes[source - 1].op == "leaf"
            self.attach(r.text, source, "copy statement" if is_leaf else f"copy statement adds {r.text}")
        elif op in ARITHMETIC or op in RELATIONAL:
            self.assign(r, op, [a, b], "expression statement")
        elif op == "load":
            self.assign(r, "[]", [a, b], "expression statement")
        elif op in UNARY or op in CASTS:
            self.assign(r, UNARY.get(op, f"{op}()"), [a], "unary expression")
        elif op == "store":
            self.operation("[]=", [r, a, b], "expression statement")
        elif statement.kind == "branch":
            relation = BIT_TESTS.get(op, op[2:])
            operands = [a] if b is None else [a, b]
            number, _ = self.operation(relation, operands, "conditional jump")
            self.nodes[number - 1].labels.append(f"({statement.target})")
        elif op in ("call", "read") and r is not None:
            name = f"call {a.text}" if op == "call" else "read"
            self.attach(r.text, self._new(name, name, []), "call")


def build_block_dag(statements: list[Statement]) -> LectureDag:
    dag = LectureDag(statements)
    seen: set[int] = set()
    for statement in statements:
        dag.add(statement, seen)
    return dag


def format_block_dag(name: str, dag: LectureDag) -> list[str]:
    """`B3 DAG:` then one line per node in creation order."""
    lines = [f"{name} DAG:"]
    for node in dag.nodes:
        if node.op == "leaf":
            lines.append(_leaf_line(node))
            continue
        children = "(" + ", ".join(f"n{c}" for c in node.children) + ")"
        labels = ", ".join(node.labels) if node.labels else "–"
        notes = f"[{'; '.join(node.notes)}]" if node.notes else ""
        line = f"  n{node.number:<3} {node.text:<5} {children:<15} label: {labels:<12} {notes}"
        lines.append(line.rstrip())
    return lines


def _leaf_line(node: LectureNode) -> str:
    """`n1   leaf  0       label: i     [copy statement]`; a leaf without names is just
    `n1   leaf  i₀`."""
    if not node.labels:
        return f"  n{node.number:<3} leaf  {node.text}"
    notes = f"[{'; '.join(node.notes)}]" if node.notes else ""
    line = f"  n{node.number:<3} leaf  {node.text:<7} label: {', '.join(node.labels):<5} {notes}"
    return line.rstrip()
