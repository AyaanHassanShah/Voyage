"""DAG-based optimization of each basic block.

PDF phase: Phase 6 (DAG-based optimization).
Concept: the DAG representation of a basic block, built by value numbering, and the
local optimizations it gives: local common subexpressions, dead code inside the block,
and folding (Dragon Book 8.5.1-8.5.4).

For each block, nodes are created as the instructions are read: a leaf for the initial
value of a variable or for a constant, an interior node (op, children) for each
computation, and every variable is attached to the node holding its current value. Before
a node is created its signature is looked up; if the same node exists and some variable
still holds it, the instruction is regenerated as a copy of that variable (local common
subexpression). Nodes whose children are constants are folded. Then the block is scanned
backwards: an assignment that is overwritten later in the block before any use is dead.
Instructions with side effects keep their place, so the regenerated code keeps the order
of everything a program can observe.
"""

from dataclasses import dataclass, field

from voyage.ir.tac import Operand, Quad
from voyage.opt.blocks import basic_blocks
from voyage.opt.defuse import (
    PURE_OPS, definitions, global_operands, is_removable, uses,
)
from voyage.opt.passes.constant_folding import folded_value
from voyage.opt.rewrite import PassResult, constant_for_value, copy_of, note_changed, note_removed


@dataclass
class Node:
    number: int
    label: str                       # operator, "const 5", or "init x" (x's value on entry)
    children: tuple[int, ...]
    variables: list[Operand] = field(default_factory=list)   # attached, in order


class BlockDag:
    """The DAG of one basic block, built instruction by instruction."""

    def __init__(self, globals_: set[Operand]) -> None:
        self.globals = globals_
        self.nodes: list[Node] = []
        self.current: dict[Operand, int] = {}          # variable -> node of its value
        self.signatures: dict[tuple, int] = {}

    def _new(self, label: str, children: tuple[int, ...]) -> int:
        node = Node(len(self.nodes) + 1, label, children)
        self.nodes.append(node)
        self.signatures[(label, children)] = node.number
        return node.number

    def leaf(self, operand: Operand) -> int:
        if operand.kind == "const":
            signature = (f"const {operand.text}", ())
            return self.signatures.get(signature) or self._new(*signature)
        if operand not in self.current:
            self.current[operand] = self._new(f"init {operand.text}", ())
        return self.current[operand]

    def attach(self, variable: Operand, node: int) -> None:
        self.current[variable] = node
        self.nodes[node - 1].variables.append(variable)

    def holder(self, node: int, exclude: Operand) -> Operand | None:
        """A variable that still holds the value of `node` (not `exclude`)."""
        for variable in self.nodes[node - 1].variables:
            if variable != exclude and self.current.get(variable) == node:
                return variable
        return None

    def add(self, quad: Quad) -> Quad:
        """Add one instruction to the DAG; return the instruction to emit for it."""
        if quad.op in PURE_OPS and quad.result.is_variable:
            value = folded_value(quad)
            if value is not None:
                constant = constant_for_value(value, quad.op)
                self.attach(quad.result, self.leaf(constant))
                return copy_of(constant, quad)
            children = tuple(self.leaf(o) for o in (quad.arg1, quad.arg2) if o is not None)
            existing = self.signatures.get((quad.op, children))
            if existing is not None:
                holder = self.holder(existing, quad.result)
                if holder is not None:
                    self.attach(quad.result, existing)
                    return copy_of(holder, quad)      # local common subexpression
            self.attach(quad.result, existing or self._new(quad.op, children))
            return quad
        if quad.op == "copy" and quad.result.is_variable:
            self.attach(quad.result, self.leaf(quad.arg1))
            return quad
        for variable in definitions(quad, self.globals):
            # A value we cannot describe (read, call, load, ...): a fresh leaf.
            self.attach(variable, self._new(f"{variable.text}?", ()))
        return quad


def remove_overwritten(quads: list[Quad], globals_: set[Operand]) -> list[bool]:
    """For each instruction of a block: keep it? An assignment is dead if the same
    variable is assigned again later in the block before any use."""
    keep = [True] * len(quads)
    overwritten: set[Operand] = set()
    for index in range(len(quads) - 1, -1, -1):
        quad = quads[index]
        target = quad.result if quad.result is not None and quad.result.is_variable else None
        if is_removable(quad) and target is not None and target in overwritten \
                and quad.op != "alloc":
            keep[index] = False
            continue
        for variable in definitions(quad, globals_):
            overwritten.add(variable)
        for variable in uses(quad, globals_):
            overwritten.discard(variable)
    return keep


def run(quads: list[Quad]) -> PassResult:
    globals_ = global_operands(quads)
    result: list[Quad] = []
    changes: list[str] = []
    for block in basic_blocks(quads):
        dag = BlockDag(globals_)
        rebuilt = [dag.add(quad) for quad in block.quads]
        keep = remove_overwritten(rebuilt, globals_)
        for offset, (old, new) in enumerate(zip(block.quads, rebuilt)):
            position = block.start + offset
            if not keep[offset]:
                changes.append(note_removed(position, old))
                continue
            if new is not old:
                changes.append(note_changed(position, old, new))
            result.append(new)
    return result, changes


def _block_dag(quads: list[Quad], globals_: set[Operand]) -> BlockDag:
    dag = BlockDag(globals_)
    for quad in quads:
        dag.add(quad)
    return dag


def describe_block_dag(quads: list[Quad]) -> list[str]:
    """The DAG of a block as a node list, each node labelled with the names attached to
    it, as in Lecture 12 (`T1, a: + n1 n2`)."""
    lines = []
    for node in _block_dag(quads, global_operands(quads)).nodes:
        children = " ".join(f"n{c}" for c in node.children)
        attached = ", ".join(v.text for v in node.variables)
        label = f"{attached}: {node.label}" if attached else node.label
        lines.append(f"n{node.number:<3} {label:<24} {children}".rstrip())
    return lines


def format_block_dags(func_name: str, quads: list[Quad]) -> list[str]:
    """The DAG of every block of a function that computes something (for `--opt`)."""
    globals_ = global_operands(quads)
    lines: list[str] = []
    for block in basic_blocks(quads):
        dag = _block_dag(block.quads, globals_)
        if not any(node.children for node in dag.nodes):
            continue   # only copies, jumps and calls: nothing to show
        lines.append(f"  {func_name}, {block.name}:")
        lines += [f"    {line}" for line in describe_block_dag(block.quads)]
    return lines
