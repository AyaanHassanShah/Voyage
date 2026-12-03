"""Small helpers shared by the optimization passes: building replacement instructions
and describing each change for the `--opt` log.

PDF phase: Phase 6 (comparison of original and optimized code).
Concept: none of its own; it keeps the passes short and their logs uniform.

Every pass takes a function's instruction list and returns a new list plus one line per
change, written with the instruction number of the *input* listing, so a reader can
look each change up in the code printed just before the pass.
"""

from dataclasses import replace

from voyage import ops
from voyage.ir.tac import Operand, Quad, const

PassResult = tuple[list[Quad], list[str]]


def note_changed(position: int, old: Quad, new: Quad) -> str:
    return f"{position + 1}: {old.text()}  =>  {new.text()}"


def note_removed(position: int, old: Quad) -> str:
    return f"{position + 1}: removed {old.text()}"


def copy_of(source: Operand, like: Quad) -> Quad:
    """`result = source`, keeping the original instruction's result and position."""
    return Quad("copy", source, None, like.result, like.line, like.col, source=like.source,
                stmt=like.stmt, outer=like.outer)


def with_operands(quad: Quad, arg1: Operand | None, arg2: Operand | None) -> Quad:
    return replace(quad, arg1=arg1, arg2=arg2)


def constant_for_value(value: ops.Value, op: str) -> Operand:
    """A constant operand for a computed value, typed by the value (chr results come
    only from the chr cast; every other Python str is a Voyage str)."""
    if op == "chr":
        return const(value, "chr")
    if isinstance(value, bool):
        return const(value, "bit")
    if isinstance(value, float):
        return const(value, "real")
    if isinstance(value, int):
        return const(value, "int")
    return const(value, "str")


def carry_marks(before: list[Quad], after: list[Quad]) -> list[Quad]:
    """A pass that deleted the instruction carrying a statement's `%` text (the first
    instruction of the statement) hands the text to the statement's first remaining
    instruction; instructions of other statements never receive it."""
    present = {(quad.stmt, quad.source) for quad in after if quad.source}
    result = list(after)
    for quad in before:
        if not quad.source or quad.stmt == 0 or (quad.stmt, quad.source) in present:
            continue
        for index, candidate in enumerate(result):
            if candidate.stmt == quad.stmt and not candidate.source:
                result[index] = replace(candidate, source=quad.source)
                present.add((quad.stmt, quad.source))
                break
    return result
