"""Loop-invariant code motion and strength reduction of induction variables, and the
preheader both of them (and induction variable elimination) put code into.

PDF phase: Phase 6 (loop optimization).
Concept: preheaders and loop-invariant code motion (Dragon Book 9.5; Lectures 13-14,
"Loop-invariant code motion"), and reduction in strength of a derived induction variable
(9.1.8; Lectures 13-14, "Strength reduction").

One loop is changed per pass run, inner (smaller) loops first. A preheader is a block
that runs once, right before the loop is entered: a new labelled block before the header
(every jump into the loop from outside goes to it), or the labelled block before the
header when it is already one (its only way out is falling into the header, and it is
the header's only predecessor outside the loop). Strength reduction replaces t = i * k by
a new temporary s, computed as s = i * k in the preheader and s = s + c*k after each
i = i + c.
"""

from dataclasses import dataclass, replace

from voyage.ir.tac import Operand, Quad, const, label, temp
from voyage.opt.block_names import BlockNames
from voyage.opt.cfg import build_cfg
from voyage.opt.defuse import ends_block, highest_number, is_jump
from voyage.opt.passes.loops import LoopOptimizer, dominators, natural_loops
from voyage.opt.rewrite import PassResult, copy_of, note_changed


@dataclass
class Preheader:
    new_label: Operand | None    # None: the block before the header is reused
    name: str                    # its label, as reports print it


def _reusable_block(analysis: LoopOptimizer) -> str | None:
    """The label of the block before the header if it already is a preheader."""
    cfg, loop = analysis.cfg, analysis.loop
    previous = loop.header - 1
    if previous < 0 or previous in loop.body:
        return None
    block = cfg.blocks[previous]
    outside = [p for p in cfg.predecessors[loop.header] if p not in loop.body]
    if outside != [previous] or block.label is None or ends_block(block.quads[-1]):
        return None
    return block.label


def plan_preheader(analysis: LoopOptimizer) -> Preheader:
    reused = _reusable_block(analysis)
    if reused is not None:
        return Preheader(None, reused)
    new_label = label(highest_number(analysis.quads, "label") + 1)
    return Preheader(new_label, new_label.text)


def preheader_note(analysis: LoopOptimizer, preheader: Preheader) -> str:
    where = analysis.header_text()
    if preheader.new_label is None:
        return f"{where}: preheader {preheader.name} (the block right before it)"
    return f"{where}: new preheader {preheader.name} before it"


def rebuild(analysis: LoopOptimizer, preheader: Preheader | None, added: list[Quad],
            removed: set[int], replacements: dict[int, Quad],
            after: dict[int, list[Quad]]) -> list[Quad]:
    """The function with `added` in the preheader, `removed` positions left out,
    `replacements` applied and `after[p]` inserted after position p."""
    quads, loop, cfg = analysis.quads, analysis.loop, analysis.cfg
    header = cfg.blocks[loop.header]
    new_label = preheader.new_label if preheader is not None else None
    previous = header.index - 1
    # A loop block that falls through into the header must now jump over a new preheader.
    falls_in = (new_label is not None and previous >= 0 and previous in loop.body
                and header.index in cfg.successors[previous]
                and cfg.blocks[previous].quads[-1].op not in ("goto", "return"))
    result: list[Quad] = []
    for position, quad in enumerate(quads):
        if position == header.start and added:
            if falls_in:
                result.append(Quad("goto", result=header.quads[0].result))
            if new_label is not None:
                result.append(Quad("label", result=new_label))
            result += added
        if position in removed:
            continue
        quad = replacements.get(position, quad)
        outside = analysis.block_of[position] not in loop.body
        if new_label is not None and outside and is_jump(quad) \
                and quad.result.text == header.label:
            quad = replace(quad, result=new_label)        # enter through the preheader
        result.append(quad)
        result += after.get(position, [])
    return result


def loops_of(quads: list[Quad], names: BlockNames | None = None):
    """Every loop with a labelled header, inner loops first, with its analysis. `names`
    gives the Step 1 block numbering reports use (by default, that of `quads`)."""
    names = names if names is not None else BlockNames(quads)
    cfg = build_cfg(quads)
    dom = dominators(cfg)
    for loop in natural_loops(cfg, dom):
        if cfg.blocks[loop.header].label is not None:
            yield LoopOptimizer(quads, cfg, loop, dom, names)


def run_licm(quads: list[Quad], names: BlockNames | None = None) -> PassResult:
    """Loop-invariant code motion on the first loop where something can move."""
    for analysis in loops_of(quads, names):
        moved = analysis.movable(analysis.invariant_positions())
        if not moved:
            continue
        preheader = plan_preheader(analysis)
        changes = [preheader_note(analysis, preheader)]
        for position in moved:
            changes.append(f"{position + 1}: moved {quads[position].text()} from "
                           f"{analysis.block_name(position)} to the preheader {preheader.name} "
                           f"({analysis.invariance_reason(position, moved)})")
        added = [quads[p] for p in moved]
        return rebuild(analysis, preheader, added, set(moved), {}, {}), changes
    return quads, []


def run_strength(quads: list[Quad], names: BlockNames | None = None) -> PassResult:
    """Strength reduction of the derived induction variables of the first loop that has
    any: t = i * k becomes t = s, with s kept equal to i * k by additions."""
    for analysis in loops_of(quads, names):
        basic = analysis.induction_variables()
        derived = analysis.derived(basic, [])
        if not derived:
            continue
        preheader = plan_preheader(analysis)
        changes = [preheader_note(analysis, preheader)]
        next_temp = highest_number(quads, "temp")
        added: list[Quad] = []
        replacements: dict[int, Quad] = {}
        after: dict[int, list[Quad]] = {}
        for position, iv, factor in derived:
            next_temp += 1
            reduced = temp(next_temp)
            old = quads[position]
            start = Quad("*", iv, const(factor, "int"), reduced, stmt=old.stmt, outer=old.outer)
            added.append(start)
            replacements[position] = copy_of(reduced, old)
            updates = []
            for definition, step in basic[iv]:
                source = quads[definition]
                update = Quad("+", reduced, const(step * factor, "int"), reduced, source.line,
                              source.col, stmt=source.stmt, outer=source.outer)
                after.setdefault(definition, []).append(update)
                updates.append(update.text())
            changes.append(note_changed(position, old, replacements[position]))
            changes.append(f"{start.text()} is computed in the preheader {preheader.name}, and "
                           f"{' / '.join(updates)} follows each change of {iv.text}")
            changes.append(f"Instead of performing multiplication ({old.text()}), the optimized "
                           f"code uses addition ({updates[0]}), which is faster.")
        return rebuild(analysis, preheader, added, set(), replacements, after), changes
    return quads, []
