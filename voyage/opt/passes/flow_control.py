"""Flow of control: remove a jump over a jump (`if c goto L2; goto L3; L2:`).

PDF phase: Phase 6 (code optimization: flow-of-control optimization).
Concept: flow-of-control optimization, "elimination of multiple jumps" (Lectures 13-14;
Dragon Book 8.7.3), on three-address code.

The jumping code of Lecture 12 writes a condition as a conditional jump to E.true
followed by `goto E.false`. When E.true is the very next label, the pair is one jump too
many: `if a <= b goto L2`, `goto L3`, `L2:` becomes `if a > b goto L3`, `L2:` (the
relational operator inverted: < and >=, <= and >, == and !=; `if x` and `ifFalse x`).
The label stays, because another jump may still use it. This is the form of the
lecture's example 2 (`If i > t1 goto (12)`). The pass runs first in every round.
"""

from dataclasses import replace

from voyage.ir.tac import NEGATED, RELATIONAL, Quad
from voyage.opt.rewrite import PassResult

INVERTED_TESTS = {"iftrue": "iffalse", "iffalse": "iftrue"}


def inverted_op(quad: Quad) -> str | None:
    """The opposite conditional jump, or None if `quad` is not a conditional jump."""
    if quad.op.startswith("if") and quad.op[2:] in RELATIONAL:
        return "if" + NEGATED[quad.op[2:]]
    return INVERTED_TESTS.get(quad.op)


def _jumps_over(quads: list[Quad], position: int) -> bool:
    """Is quads[position] a conditional jump to the label two instructions later, with
    a `goto` in between?"""
    if position + 2 >= len(quads) or inverted_op(quads[position]) is None:
        return False
    jump, after = quads[position + 1], quads[position + 2]
    return jump.op == "goto" and after.op == "label" and after.result == quads[position].result


def run(quads: list[Quad]) -> PassResult:
    result: list[Quad] = []
    changes: list[str] = []
    position = 0
    while position < len(quads):
        quad = quads[position]
        if _jumps_over(quads, position):
            jump = quads[position + 1]
            new = replace(quad, op=inverted_op(quad), result=jump.result)
            changes.append(f"{position + 1}: {quad.text()}; {jump.text()}  =>  {new.text()}")
            result.append(new)
            position += 2          # the goto disappears; the label is kept
            continue
        result.append(quad)
        position += 1
    return result, changes
