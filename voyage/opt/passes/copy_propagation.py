"""Global copy propagation using available copies.

PDF phase: Phase 6 (copy propagation, global optimization).
Concept: copy propagation (Dragon Book 9.1.5), with the "available copies" data-flow
problem: a copy `x = y` is available at a point if it occurs on every path to that point
and neither x nor y has been redefined since.

At a use of x where the copy `x = y` is available, the use is replaced by y. The copy
itself often becomes dead and is then removed by dead-code elimination. A call kills
every copy that involves a global, because the call may change globals.
"""

from voyage.ir.tac import Operand, Quad
from voyage.opt.cfg import build_cfg
from voyage.opt.dataflow import available_copies, copy_step
from voyage.opt.defuse import global_operands
from voyage.opt.rewrite import PassResult, note_changed, with_operands


def _replacement(variable: Operand | None, available: set) -> Operand | None:
    if variable is None or not variable.is_variable:
        return None
    for target, source in available:
        if target == variable:
            return source
    return None


def run(quads: list[Quad]) -> PassResult:
    cfg = build_cfg(quads)
    globals_ = global_operands(quads)
    solution = available_copies(cfg, quads, globals_)
    step = copy_step(globals_)
    result = list(quads)
    changes: list[str] = []
    for block in cfg.blocks:
        available = set(solution.inn[block.index])
        for offset, quad in enumerate(block.quads):
            position = block.start + offset
            arg1 = _replacement(quad.arg1, available) or quad.arg1
            arg2 = _replacement(quad.arg2, available) or quad.arg2
            if arg1 is not quad.arg1 or arg2 is not quad.arg2:
                result[position] = with_operands(quad, arg1, arg2)
                changes.append(note_changed(position, quad, result[position]))
            available = step(available, result[position])
    return result, changes
