"""What each TAC instruction defines and uses, and which instructions are safe to remove
or move. Shared by every analysis and pass of the optimizer.

PDF phase: Phase 6 (the facts that data-flow analysis is built on).
Concept: definitions and uses of variables (Dragon Book 9.2.4), side effects, and the
safety rules of the build prompt: a call may read and write every global (and every
array), and code that can raise a run-time error, read input or print output is never
removed or moved.

A "variable" here is an operand of kind local, global or temp. A call is treated as a
definition and a use of every global variable of the function; a `return` uses every
global, because the caller may read them after the call.
"""

from voyage.ir.tac import ARITHMETIC, CASTS, CONDITIONAL_JUMPS, RELATIONAL, Operand, Quad

# Instructions that compute result = f(arg1, arg2) and do nothing else.
PURE_OPS = set(ARITHMETIC) | set(RELATIONAL) | {"neg", "not"} | set(CASTS)
# Instructions that only write their result; if the result is dead they can go.
REMOVABLE_OPS = PURE_OPS | {"copy", "load", "size", "alloc"}
JUMPS = {"goto"} | set(CONDITIONAL_JUMPS)


def is_jump(quad: Quad) -> bool:
    return quad.op in JUMPS


def is_conditional_jump(quad: Quad) -> bool:
    return quad.op in CONDITIONAL_JUMPS


def ends_block(quad: Quad) -> bool:
    return quad.op in JUMPS or quad.op == "return"


def can_raise(quad: Quad) -> bool:
    """Could this instruction stop the program with a run-time error?"""
    if quad.op in ("/", "%"):
        divisor = quad.arg2
        return not (divisor.kind == "const" and divisor.value != 0)
    if quad.op == "chr":
        return quad.arg1.kind != "const"
    return quad.op in ("boundscheck", "call", "read")


def is_removable(quad: Quad) -> bool:
    """Can this instruction be deleted when its result is not needed?"""
    return quad.op in REMOVABLE_OPS and not can_raise(quad)


def defined_variable(quad: Quad) -> Operand | None:
    """The variable an instruction writes (calls: the result variable, if any)."""
    if quad.op in REMOVABLE_OPS or quad.op in ("read", "call"):
        if quad.result is not None and quad.result.is_variable:
            return quad.result
    return None


def definitions(quad: Quad, globals_: set[Operand]) -> list[Operand]:
    """Every variable an instruction may write: a call may change every global."""
    found = []
    target = defined_variable(quad)
    if target is not None:
        found.append(target)
    if quad.op == "call":
        found += sorted(globals_, key=lambda g: g.text)
    return found


def used_variables(quad: Quad) -> list[Operand]:
    """The variables an instruction reads directly (a store also reads its array)."""
    operands = [quad.arg1, quad.arg2]
    if quad.op == "store":
        operands.append(quad.result)
    return [o for o in operands if o is not None and o.is_variable]


def uses(quad: Quad, globals_: set[Operand]) -> list[Operand]:
    """All variables an instruction may read: calls and returns read every global."""
    found = used_variables(quad)
    if quad.op in ("call", "return"):
        found += sorted(globals_, key=lambda g: g.text)
    return found


def global_operands(quads: list[Quad]) -> set[Operand]:
    found = set()
    for quad in quads:
        for operand in (quad.arg1, quad.arg2, quad.result):
            if operand is not None and operand.kind == "global":
                found.add(operand)
    return found


def expression_key(quad: Quad) -> tuple | None:
    """(op, arg1, arg2) of a pure instruction, used for common subexpressions."""
    if quad.op in PURE_OPS:
        return (quad.op, quad.arg1, quad.arg2)
    return None


def instruction_count(quads: list[Quad]) -> int:
    """Instructions that do work (labels and begin/end markers are not counted)."""
    return sum(1 for quad in quads if quad.op not in ("label", "begin", "end"))


def highest_number(quads: list[Quad], kind: str) -> int:
    """The largest n used in a temp tn (kind "temp") or label Ln (kind "label")."""
    highest = 0
    for quad in quads:
        for operand in (quad.arg1, quad.arg2, quad.result):
            if operand is not None and operand.kind == kind:
                highest = max(highest, int(operand.text[1:]))
    return highest
