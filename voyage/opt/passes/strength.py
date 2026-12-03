"""Operator strength reduction on three-address code: `x * 2` becomes `x + x`.

PDF phase: Phase 6 (code optimization: reduction in strength).
Concept: operator strength reduction (Lectures 13-14, "replace expensive operators with
cheaper ones": `B = A x 2` becomes `B = A + A`).

A multiplication by the constant 2 (`x * 2` or `2 * x`, int 2 or real 2.0) is replaced by
an addition of the other operand to itself, which gives exactly the same value for ints
and reals. Multiplications by other powers of two are left to the peephole optimizer,
which turns them into shifts on the target machine (chapter 7). Induction-variable
strength reduction in loops is a different technique (loop optimization).
"""

from dataclasses import replace

from voyage.ir.tac import Operand, Quad
from voyage.opt.rewrite import PassResult, note_changed


def _is_two(operand: Operand | None) -> bool:
    if operand is None or operand.kind != "const" or isinstance(operand.value, bool):
        return False
    return isinstance(operand.value, (int, float)) and operand.value == 2


def run(quads: list[Quad]) -> PassResult:
    result: list[Quad] = []
    changes: list[str] = []
    for position, quad in enumerate(quads):
        if quad.op == "*" and quad.result is not None:
            other = None
            if _is_two(quad.arg2) and not _is_two(quad.arg1):
                other = quad.arg1
            elif _is_two(quad.arg1) and not _is_two(quad.arg2):
                other = quad.arg2
            if other is not None and other.is_variable:
                new = replace(quad, op="+", arg1=other, arg2=other)
                changes.append(note_changed(position, quad, new))
                result.append(new)
                continue
        result.append(quad)
    return result, changes
