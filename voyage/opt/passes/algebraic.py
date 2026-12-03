"""Algebraic simplification: replace an expression by a cheaper equivalent one.

PDF phase: Phase 6 (code optimization: algebraic transformations).
Concept: algebraic identities and reassociation of constants (Lectures 13-14, "Algebraic
simplification"; Dragon Book 8.5.4).

Rules, each only when it keeps the exact value Voyage computes:
  x + 0, 0 + x, x - 0  ->  x      (ints only: for reals -0.0 + 0.0 is 0.0, not -0.0)
  x * 1, 1 * x, x / 1  ->  x      (ints and reals: exact)
  x * 0, 0 * x, x - x  ->  0      (ints only: for reals inf * 0 and inf - inf are NaN)
  T2 = - T1 right after T1 = - x  ->  T2 = x
  T1 = c1 + x (or x + c1) right before T2 = T1 + c2  ->  T2 = (c1 + c2) + x, and the same
  with `-`, when T1 is a temporary used only there (ints only; reals would round
  differently); the then unused T1 is removed.
Nothing is ever simplified across another instruction (calls included), and a division
or modulo is never removed: `x / x`, `x % x` and `0 / x` may raise R402/R403.
"""

from dataclasses import replace

from voyage.ir.tac import Operand, Quad, const
from voyage.opt.rewrite import PassResult, copy_of, note_changed, note_removed


def _is_number(operand: Operand | None, value: int) -> bool:
    """Is the operand the constant `value` (an int or a real, never a bit)?"""
    if operand is None or operand.kind != "const" or isinstance(operand.value, bool):
        return False
    return isinstance(operand.value, (int, float)) and operand.value == value


def _is_int_const(operand: Operand | None) -> bool:
    return (operand is not None and operand.kind == "const"
            and isinstance(operand.value, int) and not isinstance(operand.value, bool))


def _identity(quad: Quad) -> Operand | None:
    """The operand the instruction equals, or a 0 constant, or None."""
    op, a, b, is_int = quad.op, quad.arg1, quad.arg2, quad.type_name == "int"
    if op == "*" and _is_number(b, 1):
        return a
    if op == "*" and _is_number(a, 1):
        return b
    if op == "/" and _is_number(b, 1):
        return a
    if not is_int:
        return None
    if op in ("+", "-") and _is_number(b, 0):
        return a
    if op == "+" and _is_number(a, 0):
        return b
    if op == "*" and (_is_number(a, 0) or _is_number(b, 0)):
        return const(0, "int")
    if op == "-" and a == b and a.is_variable:
        return const(0, "int")
    return None


def _uses(quads: list[Quad], name: Operand) -> int:
    """How many times `name` is read in the function (a store also reads its array)."""
    count = 0
    for quad in quads:
        for operand in (quad.arg1, quad.arg2):
            if operand == name:
                count += 1
        if quad.op == "store" and quad.result == name:
            count += 1
    return count


def _reassociated(first: Quad, second: Quad) -> Quad | None:
    """T1 = c1 + x / x + c1 / x - c1 followed by T2 = T1 + c2 / c2 + T1 / T1 - c2:
    T2 = (c1 ± c2) + x, or x - (c1 + c2)."""
    if first.op not in ("+", "-") or second.op not in ("+", "-"):
        return None
    if first.type_name != "int" or second.type_name != "int":
        return None
    t1 = first.result
    if first.op == "+" and _is_int_const(first.arg1):
        c1, x = first.arg1.value, first.arg2
    elif _is_int_const(first.arg2):
        c1, x = (first.arg2.value if first.op == "+" else -first.arg2.value), first.arg1
    else:
        return None
    if second.op == "+" and second.arg2 == t1 and _is_int_const(second.arg1):
        c2 = second.arg1.value
    elif second.arg1 == t1 and _is_int_const(second.arg2):
        c2 = second.arg2.value if second.op == "+" else -second.arg2.value
    else:
        return None
    total = c1 + c2
    if total < 0:
        return replace(second, op="-", arg1=x, arg2=const(-total, "int"))
    return replace(second, op="+", arg1=const(total, "int"), arg2=x)


def run(quads: list[Quad]) -> PassResult:
    result: list[Quad] = []
    changes: list[str] = []
    position = 0
    while position < len(quads):
        quad = quads[position]
        following = quads[position + 1] if position + 1 < len(quads) else None
        if following is not None and quad.result is not None and quad.result.kind == "temp" \
                and _uses(quads, quad.result) == 1:
            merged = _reassociated(quad, following)
            if merged is not None:
                changes.append(note_removed(position, quad))
                changes.append(note_changed(position + 1, following, merged))
                result.append(merged)
                position += 2
                continue
        new = _simplified(quad, result[-1] if result else None)
        if new is not None:
            changes.append(note_changed(position, quad, new))
            result.append(new)
        else:
            result.append(quad)
        position += 1
    return result, changes


def _simplified(quad: Quad, previous: Quad | None) -> Quad | None:
    if quad.op in ("+", "-", "*", "/") and quad.result is not None:
        value = _identity(quad)
        if value is not None:
            return copy_of(value, quad)
    # - (- x): this instruction negates the result of the one right before it.
    if quad.op == "neg" and previous is not None and previous.op == "neg" \
            and quad.arg1 == previous.result:
        return copy_of(previous.arg1, quad)
    return None
