"""The induction variables of every loop, as a table (Step 2 of `--opt`).

PDF phase: Phase 6 (loop optimization: induction variable detection).
Concept: basic and derived induction variables (Dragon Book 9.1.8; Lectures 13-14).

For each natural loop (inner loops first): its blocks and header, then one row per basic
induction variable (it changes in the loop only by i = i + c) and per derived one
(t = i * k, so it changes by k*c whenever i changes). Presentation of the analysis in
`passes/loops.py`; strength reduction and elimination use the same facts.
"""

from voyage.ir.tac import Quad
from voyage.opt.block_names import BlockNames
from voyage.opt.passes.loop_motion import loops_of
from voyage.opt.passes.loops import LoopOptimizer
from voyage.semantic.symbol_view import pipe_table

HEADERS = ["Variable", "Kind", "Form", "Step"]


def _rows(analysis: LoopOptimizer) -> list[list[str]]:
    basic = analysis.induction_variables()
    rows = []
    for variable, steps in basic.items():
        forms = "; ".join(analysis.quads[p].text() for p, _ in steps)
        shown = "; ".join(f"{step:+d}" for _, step in steps)
        rows.append([variable.text, "basic", forms, shown])
    for position, iv, factor in analysis.derived(basic, []):
        quad = analysis.quads[position]
        shown = "; ".join(f"{step * factor:+d}" for _, step in basic[iv])
        rows.append([quad.result.text, "derived", quad.text(), shown])
    return rows


def induction_tables(quads: list[Quad]) -> list[str]:
    """One table per loop of `quads`, blocks named as Step 1 names them for `quads`."""
    names = BlockNames(quads)
    lines = ["Induction variables (strength reduction, induction variable elimination)"]
    found = False
    for analysis in loops_of(quads, names):
        found = True
        indexes = {names.index(quads, analysis.cfg.blocks[b].start) for b in analysis.loop.body}
        blocks = ", ".join(f"B{i}" for i in sorted(indexes))
        header = analysis.block_name(analysis.cfg.blocks[analysis.loop.header].start)
        lines.append(f"Loop {blocks} (header {header}):")
        rows = _rows(analysis)
        lines += pipe_table(HEADERS, rows) if rows else ["  (no induction variables)"]
    if not found:
        lines.append("  (no loops)")
    return lines
