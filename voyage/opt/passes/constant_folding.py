"""Constant folding: compute at compile time what only involves constants.

PDF phase: Phase 6 (constant folding).
Concept: constant folding (Dragon Book 8.5.4 and 9.4).

An instruction `x = c1 op c2` whose operands are both constants becomes `x = c` with the
value computed by Voyage's own operator semantics (voyage/ops.py), so the result is
exactly what the program would compute at run time. A conditional jump on constants
becomes an unconditional `goto` (condition always true) or disappears (always false),
which may leave code unreachable for dead-code elimination. An operation that would
raise a run-time error (division by zero, chr out of range) is left alone, so the error
still happens when the program runs.
"""

from voyage import ops
from voyage.ir.tac import CASTS, RELATIONAL, Quad
from voyage.opt.defuse import PURE_OPS
from voyage.opt.rewrite import PassResult, constant_for_value, copy_of, note_changed, note_removed


def _all_constant(quad: Quad) -> bool:
    operands = [o for o in (quad.arg1, quad.arg2) if o is not None]
    return bool(operands) and all(o.kind == "const" for o in operands)


def folded_value(quad: Quad) -> ops.Value | None:
    """The value of a pure instruction with constant operands, or None if it cannot be
    folded (not constant, or it would raise a run-time error)."""
    if quad.op not in PURE_OPS or not _all_constant(quad):
        return None
    try:
        if quad.op == "neg":
            return ops.unary("-", quad.arg1.value)
        if quad.op == "not":
            return ops.unary("not", quad.arg1.value)
        if quad.op in CASTS:
            return ops.cast(quad.op, quad.arg1.value)
        return ops.binary(quad.op, quad.arg1.value, quad.arg2.value)
    except ops.VoyageRuntimeError:
        return None


def _jump_outcome(quad: Quad) -> bool | None:
    """True/False for a conditional jump on constants, None if it is not one."""
    if quad.op.startswith("if") and quad.op[2:] in RELATIONAL and _all_constant(quad):
        return bool(ops.binary(quad.op[2:], quad.arg1.value, quad.arg2.value))
    if quad.op in ("iftrue", "iffalse") and quad.arg1.kind == "const":
        return bool(quad.arg1.value) == (quad.op == "iftrue")
    return None


def run(quads: list[Quad]) -> PassResult:
    result: list[Quad] = []
    changes: list[str] = []
    for position, quad in enumerate(quads):
        value = folded_value(quad)
        if value is not None:
            new = copy_of(constant_for_value(value, quad.op), quad)
            result.append(new)
            changes.append(note_changed(position, quad, new))
            continue
        outcome = _jump_outcome(quad)
        if outcome is True:
            new = Quad("goto", result=quad.result, line=quad.line, col=quad.col,
                       source=quad.source, stmt=quad.stmt, outer=quad.outer)
            result.append(new)
            changes.append(note_changed(position, quad, new))
        elif outcome is False:
            changes.append(note_removed(position, quad))   # never jumps: falls through
        else:
            result.append(quad)
    return result, changes
