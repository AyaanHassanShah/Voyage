"""Dead-code elimination: unreachable blocks, and assignments whose value is never used.

PDF phase: Phase 6 (dead-code elimination).
Concept: unreachable-code removal on the flow graph, and dead-code elimination with the
live-variables data-flow problem (Dragon Book 9.1.6 and 9.2.5).

First, every block that cannot be reached from the entry of the function is deleted
(for example the branch of an `if` whose condition was folded to a constant), and a
`goto` to the label that comes next. Then each
block is walked backwards from the variables live at its end: an instruction that only
computes a value (copy, arithmetic, load, ...) whose result is not live is deleted, as is
a useless self-copy `x = x`. Instructions that print, read, store, call, jump or could
raise a run-time error are never deleted.
"""

from voyage.ir.tac import Quad
from voyage.opt.cfg import build_cfg
from voyage.opt.dataflow import live_variables, step_live
from voyage.opt.defuse import global_operands, is_removable
from voyage.opt.rewrite import PassResult, note_removed


def remove_unreachable(quads: list[Quad]) -> PassResult:
    cfg = build_cfg(quads)
    reachable = cfg.reachable()
    result: list[Quad] = []
    changes: list[str] = []
    for block in cfg.blocks:
        for offset, quad in enumerate(block.quads):
            if block.index in reachable or quad.op in ("begin", "end"):
                result.append(quad)
            else:
                changes.append(note_removed(block.start + offset, quad) + " (unreachable)")
    return result, changes


def remove_dead_assignments(quads: list[Quad]) -> PassResult:
    cfg = build_cfg(quads)
    globals_ = global_operands(quads)
    solution = live_variables(cfg, globals_)
    keep = [True] * len(quads)
    changes: list[str] = []
    for block in cfg.blocks:
        live = set(solution.out[block.index])
        for offset in range(len(block.quads) - 1, -1, -1):
            quad = block.quads[offset]
            position = block.start + offset
            self_copy = quad.op == "copy" and quad.arg1 == quad.result
            dead = is_removable(quad) and quad.result not in live
            if self_copy or dead:
                keep[position] = False
                changes.append(note_removed(position, quad))
                continue
            live = step_live(live, quad, globals_)
    changes.sort(key=lambda note: int(note.split(":")[0]))
    return [quad for quad, kept in zip(quads, keep) if kept], changes


def _label_comes_next(quads: list[Quad], position: int, target) -> bool:
    """Is `target` among the labels right after `position` (only labels in between)?"""
    for quad in quads[position + 1:]:
        if quad.op != "label":
            return False
        if quad.result == target:
            return True
    return False


def remove_jumps_to_next(quads: list[Quad]) -> PassResult:
    """A `goto L` followed directly by `L:` does nothing (the lecture's jumping code
    produces it, for example `goto L2` / `L2:` after a condition that is always true)."""
    result: list[Quad] = []
    changes: list[str] = []
    for position, quad in enumerate(quads):
        if quad.op == "goto" and _label_comes_next(quads, position, quad.result):
            changes.append(note_removed(position, quad) + " (jump to the next instruction)")
            continue
        result.append(quad)
    return result, changes


def run_unreachable(quads: list[Quad]) -> PassResult:
    """The pipeline's "unreachable code elimination": unreachable blocks, then (on the
    next round, so the logged numbers stay right) jumps to the next instruction."""
    for step in (remove_unreachable, remove_jumps_to_next):
        changed_quads, changes = step(quads)
        if changes:
            return changed_quads, changes
    return quads, []


def run_dead(quads: list[Quad]) -> PassResult:
    """The pipeline's "dead-code elimination": assignments whose value is never used."""
    return remove_dead_assignments(quads)


def run(quads: list[Quad]) -> PassResult:
    """Both steps as one pass (used by the tests of each step)."""
    # Each step reports alone; the next steps run on the next pipeline round, so every
    # logged instruction number refers to the listing shown before the pass.
    for step in (remove_unreachable, remove_jumps_to_next):
        changed_quads, changes = step(quads)
        if changes:
            return changed_quads, changes
    return remove_dead_assignments(quads)
