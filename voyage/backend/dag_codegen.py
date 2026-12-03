"""DAG-based code generation order: expression trees of a block evaluated in the order
given by Sethi-Ullman numbers.

PDF phase: Phase 7 (DAG-based code generation).
Concept: generating code from the DAG/expression trees of a basic block, and the
Sethi-Ullman algorithm for labeling a tree with the number of registers needed to
evaluate it without storing (Dragon Book 8.10.1-8.10.2).

In each block, a run of side-effect-free instructions writing single-use temporaries
forms expression trees: a temporary used exactly once, later in the same run, is an
interior node; the other results are roots. Labels: a variable leaf on the left needs 1
register, a right leaf needs 1 (0 if it is a constant, which can be an immediate); a node
with children labelled l1, l2 needs max(l1, l2) if they differ and l1 + 1 if equal.
Each root is then emitted by visiting the child with the larger label first, so the
subtree that needs more registers is evaluated while the fewest values are being held.
Instructions with side effects, and roots, keep their original order.
"""

from dataclasses import dataclass, field

from voyage.ir.tac import Operand, Quad
from voyage.opt.blocks import basic_blocks
from voyage.opt.defuse import PURE_OPS, can_raise, used_variables


@dataclass
class TreeNote:
    """A tree whose evaluation order was chosen by its Sethi-Ullman label."""

    root: str             # the root instruction's text
    label: int
    order: list[str]      # the instructions in evaluation order
    tree: list[str] = field(default_factory=list)   # the tree, each node with its label


def _counts(quads: list[Quad]) -> tuple[dict[Operand, int], dict[Operand, int]]:
    definitions: dict[Operand, int] = {}
    uses: dict[Operand, int] = {}
    for quad in quads:
        if quad.result is not None and quad.result.kind == "temp" and quad.op != "store":
            definitions[quad.result] = definitions.get(quad.result, 0) + 1
        for operand in used_variables(quad):
            uses[operand] = uses.get(operand, 0) + 1
    return definitions, uses


def _is_tree_material(quad: Quad, definitions: dict[Operand, int]) -> bool:
    return (quad.op in PURE_OPS and not can_raise(quad) and quad.result.kind == "temp"
            and definitions.get(quad.result) == 1)


def sethi_ullman_label(quad: Quad, interior: dict[Operand, Quad], labels: dict[int, int]) -> int:
    """The label of one node; `labels` maps id(instruction) to the labels found so far
    (instructions are mutable dataclasses, so they are keyed by identity)."""
    def operand_label(operand: Operand | None, left: bool) -> int:
        if operand is None:
            return 0
        if operand in interior:
            return labels[id(interior[operand])]
        if operand.kind == "const" and not left:
            return 0                     # an immediate operand needs no register
        return 1
    left = operand_label(quad.arg1, True)
    right = operand_label(quad.arg2, False)
    if quad.arg2 is None:
        return max(1, left)
    return left + 1 if left == right else max(left, right)


def _order_run(run: list[Quad], uses: dict[Operand, int]) -> tuple[list[Quad], list[TreeNote]]:
    defined_at = {quad.result: index for index, quad in enumerate(run)}
    interior: dict[Operand, Quad] = {}
    for index, quad in enumerate(run):
        for operand in (quad.arg1, quad.arg2):
            if (operand in defined_at and defined_at[operand] < index
                    and uses.get(operand) == 1):
                interior[operand] = run[defined_at[operand]]
    labels: dict[int, int] = {}
    for quad in run:
        labels[id(quad)] = sethi_ullman_label(quad, interior, labels)

    def tree_lines(quad: Quad, depth: int) -> list[str]:
        """The node, then its children indented (leaves are names and constants)."""
        lines = [f"{'  ' * depth}{quad.text()}   label {labels[id(quad)]}"]
        for operand, left in ((quad.arg1, True), (quad.arg2, False)):
            if operand is None:
                continue
            if operand in interior:
                lines += tree_lines(interior[operand], depth + 1)
            else:
                leaf = 0 if operand.kind == "const" and not left else 1
                lines.append(f"{'  ' * (depth + 1)}{operand.text}   label {leaf}")
        return lines

    def visit(quad: Quad, out: list[Quad]) -> None:
        children = [interior[o] for o in (quad.arg1, quad.arg2) if o in interior]
        if len(children) == 2 and labels[id(children[1])] > labels[id(children[0])]:
            children.reverse()           # the subtree needing more registers goes first
        for child in children:
            visit(child, out)
        out.append(quad)

    ordered: list[Quad] = []
    notes: list[TreeNote] = []
    interior_quads = {id(q) for q in interior.values()}
    for quad in run:
        if id(quad) in interior_quads:
            continue
        tree: list[Quad] = []
        visit(quad, tree)
        ordered += tree
        if len(tree) > 1:
            notes.append(TreeNote(quad.text(), labels[id(quad)], [q.text() for q in tree],
                                  tree_lines(quad, 0)))
    return ordered, notes


def order_for_codegen(quads: list[Quad]) -> tuple[list[Quad], list[TreeNote]]:
    """Reorder each block's expression trees by Sethi-Ullman labels."""
    definitions, uses = _counts(quads)
    result: list[Quad] = []
    notes: list[TreeNote] = []
    for block in basic_blocks(quads):
        run: list[Quad] = []
        for quad in block.quads + [None]:
            if quad is not None and _is_tree_material(quad, definitions):
                run.append(quad)
                continue
            if run:
                ordered, run_notes = _order_run(run, uses)
                result += ordered
                notes += run_notes
                run = []
            if quad is not None:
                result.append(quad)
    return result, notes
