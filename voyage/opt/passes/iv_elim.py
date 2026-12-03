"""Induction variable elimination: after strength reduction, the loop test uses the
derived variable and the basic one disappears.

PDF phase: Phase 6 (loop optimization).
Concept: induction variable elimination (Dragon Book 9.1.8; Lectures 13-14: "If i is
used only to compute T and in the test, replace the test i <= n by T <= c * n").

Conservative. A basic induction variable i (one update i = i + c in the loop) is
eliminated only if the header's test compares i with a constant or loop-invariant n, i is
read in the loop only by its own update, the test and bound checks that cannot fail, i is
dead after the loop, and strength reduction left s = i * k (k > 0) in the preheader with
s = s + c*k right after i's update. The test becomes s relop k * n (Voyage ints do not
overflow, so the two tests agree), and the update and those bound checks are removed. A
bound check `boundscheck a, i` cannot fail when the test keeps i between two constants
inside the bounds of a, from the moment i passed the test until the check.
"""

from dataclasses import replace

from voyage.ir.tac import Operand, Quad, const, temp
from voyage.opt.block_names import BlockNames
from voyage.opt.defuse import highest_number, uses
from voyage.opt.passes.loop_motion import loops_of, plan_preheader, rebuild
from voyage.opt.passes.loops import HeaderTest, LoopOptimizer, increment, is_int_constant, mirrored
from voyage.opt.rewrite import PassResult, note_changed, note_removed


def _array_size(quads: list[Quad], array: Operand) -> int | None:
    """The element count of a local array (from its `alloc`); None for a parameter."""
    for quad in quads:
        if quad.op == "alloc" and quad.result == array and quad.arg1.value[1] is not None:
            return quad.arg1.value[1]
    return None


def _range(a: LoopOptimizer, test: HeaderTest, iv: Operand, step: int) -> tuple[int, int] | None:
    """The smallest and largest value i can have in the body: from its value on entry,
    moving by `step`, up to (or down to) the constant of the test."""
    relation = test.relation if test.left == iv else mirrored(test.relation)
    bound = test.right if test.left == iv else test.left
    start = a.entry_constant(iv, test.position)
    if not is_int_constant(bound) or not isinstance(start, int) or isinstance(start, bool):
        return None
    if step > 0 and relation in ("<=", "<"):
        return start, bound.value - (1 if relation == "<" else 0)
    if step < 0 and relation in (">=", ">"):
        return bound.value + (1 if relation == ">" else 0), start
    return None


def safe_checks(a: LoopOptimizer, test: HeaderTest, iv: Operand,
                step: int) -> list[tuple[int, str]]:
    """Positions (and reasons) of the bound checks of i in the loop that cannot fail."""
    found = []
    span = _range(a, test, iv, step)
    header = a.loop.header
    if span is None or a.cfg.predecessors[test.body_block] != [header]:
        return found
    at_test = {d for d in a.reaching_at[test.position] if d[1] == iv}
    for position in a.positions:
        quad = a.quads[position]
        if quad.op != "boundscheck" or quad.arg2 != iv:
            continue
        size = _array_size(a.quads, quad.arg1)
        same_value = {d for d in a.reaching_at[position] if d[1] == iv} == at_test
        guarded = test.body_block in a.dom[a.block_of[position]]
        if size is not None and same_value and guarded and 0 <= span[0] and span[1] < size:
            found.append((position, f"{quad.text()} cannot fail: {iv.text} stays within "
                                    f"{span[0]}..{span[1]} and {quad.arg1.text} has {size} elements"))
    return found


def _partner(a: LoopOptimizer, test: HeaderTest, iv: Operand, update: int,
             step: int) -> tuple[Operand, int] | None:
    """(s, k): s = s + step*k right after i's update, and s = i * k on entry."""
    following = update + 1
    if following not in a.inside or a.block_of[following] != a.block_of[update]:
        return None
    reduced = a.quads[following].result
    if reduced is None or reduced.kind != "temp" or a.defs_in_loop.get(reduced) != [following]:
        return None
    added = increment(a.quads[following], reduced)
    outside = [d for d in a.reaching_at[test.position]
               if d[1] == reduced and d[0] not in a.inside]
    if added is None or len(outside) != 1 or outside[0][0] < 0:
        return None
    start = a.quads[outside[0][0]]
    if start.op != "*":
        return None
    factor = start.arg2 if start.arg1 == iv else start.arg1 if start.arg2 == iv else None
    if not is_int_constant(factor) or factor.value <= 0 or added != step * factor.value:
        return None
    iv_on_entry = {d for d in a.reaching_at[test.position] if d[1] == iv and d[0] not in a.inside}
    if {d for d in a.reaching_at[outside[0][0]] if d[1] == iv} != iv_on_entry:
        return None
    return reduced, factor.value


def _eliminate(a: LoopOptimizer) -> PassResult | None:
    test = a.header_test()
    if test is None:
        return None
    for iv, steps in a.induction_variables().items():
        if len(steps) != 1 or iv not in (test.left, test.right):
            continue
        update, step = steps[0]
        bound = test.right if test.left == iv else test.left
        if bound == iv or (bound.kind != "const" and bound in a.defs_in_loop):
            continue
        if bound.kind == "const" and not is_int_constant(bound):
            continue
        if any(iv in a.live.inn[after] for _, after in a.exits):
            continue                                   # i is still needed after the loop
        checks = safe_checks(a, test, iv, step)
        allowed = {update, test.position} | {p for p, _ in checks}
        if any(iv in uses(a.quads[p], a.globals) for p in a.positions if p not in allowed):
            continue                                   # i is read for something else
        partner = _partner(a, test, iv, update, step)
        if partner is not None:
            return _rewrite(a, test, iv, bound, update, checks, partner)
    return None


def _rewrite(a: LoopOptimizer, test: HeaderTest, iv: Operand, bound: Operand, update: int,
             checks: list, partner: tuple[Operand, int]) -> PassResult:
    reduced, factor = partner
    changes = [f"{a.header_text()}: {iv.text} is used only in "
               f"its own update and the loop test, and {reduced.text} = {factor} * {iv.text} "
               f"is kept up to date, so the test uses {reduced.text}"]
    preheader = None
    added: list[Quad] = []
    if bound.kind == "const":
        new_bound = const(factor * bound.value, "int")
    else:
        preheader = plan_preheader(a)
        new_bound = temp(highest_number(a.quads, "temp") + 1)
        added.append(Quad("*", bound, const(factor, "int"), new_bound))
        changes.append(f"{added[0].text()} is computed in the preheader {preheader.name}")
    old_test = a.quads[test.position]
    if test.left == iv:
        new_test = replace(old_test, arg1=reduced, arg2=new_bound)
    else:
        new_test = replace(old_test, arg1=new_bound, arg2=reduced)
    changes.append(note_changed(test.position, old_test, new_test))
    for position, reason in checks:
        changes.append(note_removed(position, a.quads[position]))
        changes.append(reason)
    changes.append(note_removed(update, a.quads[update]))
    changes.append(f"{iv.text} is not used after the loop, so its update is removed")
    removed = {update} | {p for p, _ in checks}
    return rebuild(a, preheader, added, removed, {test.position: new_test}, {}), changes


def run(quads: list[Quad], names: BlockNames | None = None) -> PassResult:
    for analysis in loops_of(quads, names):
        outcome = _eliminate(analysis)
        if outcome is not None:
            return outcome
    return quads, []
