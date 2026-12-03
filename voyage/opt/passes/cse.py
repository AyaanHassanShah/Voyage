"""Global common subexpression elimination using available expressions.

PDF phase: Phase 6 (common subexpression elimination, global optimization).
Concept: global common subexpressions found with the available-expressions data-flow
problem (Dragon Book 9.2.6 and 9.1.4).

An expression `y op z` is available at a point if every path to it computes `y op z`
and does not change y or z afterwards. If an instruction `x = y op z` finds its
expression available, the value was already computed. For every such redundant
expression e we create one new temporary u: every computation of e that is not itself
redundant becomes `u = y op z; w = u`, and every redundant one becomes `x = u`. Along
every path u was set by the last computation of e, so it holds the right value. Copy
propagation and dead-code elimination then remove the extra copies.
"""

from voyage.ir.tac import Quad, temp
from voyage.opt.cfg import build_cfg
from voyage.opt.dataflow import available_expressions, expression_step
from voyage.opt.defuse import expression_key, global_operands, highest_number
from voyage.opt.rewrite import PassResult, copy_of, note_changed


def _redundant_keys(cfg, solution, step) -> list[tuple]:
    """Expressions computed somewhere they are already available, in first-seen order."""
    found: list[tuple] = []
    for block in cfg.blocks:
        available = set(solution.inn[block.index])
        for quad in block.quads:
            key = expression_key(quad)
            if key is not None and key in available and key not in found:
                found.append(key)
            available = step(available, quad)
    return found


def run(quads: list[Quad]) -> PassResult:
    cfg = build_cfg(quads)
    globals_ = global_operands(quads)
    solution = available_expressions(cfg, quads, globals_)
    step = expression_step(globals_)
    redundant = _redundant_keys(cfg, solution, step)
    if not redundant:
        return quads, []
    next_temp = highest_number(quads, "temp")
    holders = {}
    for key in redundant:
        next_temp += 1
        holders[key] = temp(next_temp)
    result: list[Quad] = []
    changes: list[str] = []
    for block in cfg.blocks:
        available = set(solution.inn[block.index])
        for offset, quad in enumerate(block.quads):
            position = block.start + offset
            key = expression_key(quad)
            if key in holders:
                holder = holders[key]
                if key in available:
                    new = copy_of(holder, quad)               # reuse the earlier value
                    result.append(new)
                    changes.append(note_changed(position, quad, new))
                else:
                    compute = Quad(quad.op, quad.arg1, quad.arg2, holder, quad.line, quad.col,
                                   source=quad.source, stmt=quad.stmt, outer=quad.outer)
                    keep = copy_of(holder, quad)
                    keep.source = ""                  # the statement starts at `compute`
                    result += [compute, keep]
                    changes.append(f"{position + 1}: {quad.text()}  =>  {compute.text()}; "
                                   f"{keep.text()}")
            else:
                result.append(quad)
            available = step(available, quad)
    return result, changes
