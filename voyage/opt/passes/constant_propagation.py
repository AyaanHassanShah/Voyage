"""Global constant propagation using reaching definitions.

PDF phase: Phase 6 (constant propagation, global optimization).
Concept: constant propagation driven by reaching definitions (Dragon Book 9.2.4 and 9.4).

At each use of a variable x, look at the definitions of x that reach that point along
any path. If every one of them is a copy `x = c` of the same constant c, the use can be
replaced by c. A definition reaching from the start of the function (a parameter or a
global) or from an instruction such as `read`, a call or an arithmetic result is not a
known constant, so it blocks the replacement. Folding then simplifies what becomes
constant.
"""

from voyage.ir.tac import Operand, Quad
from voyage.opt.cfg import build_cfg
from voyage.opt.dataflow import reaching_definitions, step_reaching
from voyage.opt.defuse import global_operands
from voyage.opt.rewrite import PassResult, note_changed, with_operands


def _known_constant(variable: Operand | None, reaching: set, quads: list[Quad]) -> Operand | None:
    if variable is None or not variable.is_variable:
        return None
    found: Operand | None = None
    for position, defined in reaching:
        if defined != variable:
            continue
        if position < 0:
            return None                      # the value it had on entry: unknown
        definition = quads[position]
        if definition.op != "copy" or definition.arg1.kind != "const":
            return None
        if found is not None and found != definition.arg1:
            return None                      # two different constants reach this use
        found = definition.arg1
    return found


def run(quads: list[Quad]) -> PassResult:
    cfg = build_cfg(quads)
    globals_ = global_operands(quads)
    solution = reaching_definitions(cfg, quads, globals_)
    result = list(quads)
    changes: list[str] = []
    for block in cfg.blocks:
        reaching = set(solution.inn[block.index])
        for offset, quad in enumerate(block.quads):
            position = block.start + offset
            arg1 = _known_constant(quad.arg1, reaching, quads) or quad.arg1
            arg2 = _known_constant(quad.arg2, reaching, quads) or quad.arg2
            if arg1 is not quad.arg1 or arg2 is not quad.arg2:
                result[position] = with_operands(quad, arg1, arg2)
                changes.append(note_changed(position, quad, result[position]))
            reaching = step_reaching(reaching, position, quad, globals_)
    return result, changes
