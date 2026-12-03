"""Loop analysis: dominators, natural loops, loop-invariant computations and induction
variables. The transformations that use it are in `loop_motion.py` and `iv_elim.py`.

PDF phase: Phase 6 (loop optimization).
Concept: dominators (Dragon Book 9.6.1, an iterative data-flow problem), natural loops
from back edges (9.6.6), detection of loop-invariant computations (9.5.2) and of basic
and derived induction variables (9.1.8; Lectures 13-14).

A back edge B -> H is an edge whose head H dominates its tail B; its natural loop is H
plus every block that reaches B without passing through H. An instruction is invariant
if its operands are constants or are defined only outside the loop (or by one invariant
instruction). It may move to the preheader under the conditions of `movable`. A basic
induction variable i changes in the loop only by i = i + c; a derived one is t = i * k.
"""

from dataclasses import dataclass

from voyage import ops
from voyage.ir.tac import CONDITIONAL_JUMPS, NEGATED, RELATIONAL, Operand, Quad
from voyage.opt.block_names import BlockNames
from voyage.opt.cfg import CFG, build_cfg
from voyage.opt.dataflow import live_variables, reaching_definitions, step_reaching
from voyage.opt.defuse import (
    PURE_OPS, can_raise, definitions, global_operands,
)

# Instructions with no effect besides their result (or a jump): nothing seen from outside
# happens when they run, so an error raised after them is not moved past anything.
QUIET_OPS = PURE_OPS | {"copy", "load", "size", "label", "goto"} | set(CONDITIONAL_JUMPS)


@dataclass
class Loop:
    header: int
    body: set[int]


def dominators(cfg: CFG) -> list[set[int]]:
    """dom[B] = the blocks every path from the entry to B goes through (B included)."""
    reachable = cfg.reachable()
    dom = [set(reachable) if b in reachable else {b} for b in range(len(cfg.blocks))]
    if cfg.blocks:
        dom[0] = {0}
    changed = True
    while changed:
        changed = False
        for block in sorted(reachable):
            if block == 0:
                continue
            preds = [p for p in cfg.predecessors[block] if p in reachable]
            new = set(dom[preds[0]]) if preds else set()
            for pred in preds[1:]:
                new &= dom[pred]
            new.add(block)
            if new != dom[block]:
                dom[block] = new
                changed = True
    return dom


def natural_loops(cfg: CFG, dom: list[set[int]]) -> list[Loop]:
    """One loop per header (loops sharing a header are merged), smallest first."""
    reachable = cfg.reachable()
    bodies: dict[int, set[int]] = {}
    for tail in sorted(reachable):
        for head in cfg.successors[tail]:
            if head not in dom[tail]:
                continue                       # not a back edge
            body = bodies.setdefault(head, {head})
            body.add(tail)
            pending = [tail] if tail != head else []
            while pending:
                block = pending.pop()
                for pred in cfg.predecessors[block]:
                    if pred in reachable and pred not in body:
                        body.add(pred)
                        pending.append(pred)
    loops = [Loop(header, body) for header, body in bodies.items()]
    return sorted(loops, key=lambda loop: (len(loop.body), loop.header))


def describe_loops(quads: list[Quad]) -> list[str]:
    cfg = build_cfg(quads)
    loops = natural_loops(cfg, dominators(cfg))
    if not loops:
        return ["  loops: none"]
    return [f"  loop: header {cfg.blocks[loop.header].name}, blocks "
            + ", ".join(cfg.blocks[b].name for b in sorted(loop.body)) for loop in loops]


def is_int_constant(operand: Operand | None) -> bool:
    return (operand is not None and operand.kind == "const"
            and isinstance(operand.value, int) and not isinstance(operand.value, bool))


def increment(quad: Quad, variable: Operand) -> int | None:
    """c if the instruction is variable = variable + c (or - c, or c + variable)."""
    if quad.result != variable:
        return None
    if quad.op == "+" and quad.arg1 == variable and is_int_constant(quad.arg2):
        return quad.arg2.value
    if quad.op == "+" and quad.arg2 == variable and is_int_constant(quad.arg1):
        return quad.arg1.value
    if quad.op == "-" and quad.arg1 == variable and is_int_constant(quad.arg2):
        return -quad.arg2.value
    return None


def mirrored(relation: str) -> str:
    """The relation with its operands swapped: a < b is b > a."""
    return {"<": ">", ">": "<", "<=": ">=", ">=": "<=", "==": "==", "!=": "!="}[relation]


@dataclass
class HeaderTest:
    position: int       # the conditional jump at the end of the header
    relation: str       # the relation that holds when the loop body runs
    left: Operand
    right: Operand
    body_block: int     # the header's successor inside the loop


class LoopOptimizer:
    """Analyses of one function, used to optimize one loop."""

    def __init__(self, quads: list[Quad], cfg: CFG, loop: Loop, dom: list[set[int]],
                 names: BlockNames | None = None) -> None:
        self.quads, self.cfg, self.loop, self.dom = quads, cfg, loop, dom
        # Reports name blocks as Step 1 does (the optimizer's own blocks stay internal).
        self.names = names if names is not None else BlockNames(quads)
        self.globals = global_operands(quads)
        self.block_of: dict[int, int] = {}
        for block in cfg.blocks:
            for offset in range(len(block.quads)):
                self.block_of[block.start + offset] = block.index
        self.positions = [p for p in range(len(quads)) if self.block_of[p] in loop.body]
        self.inside = set(self.positions)
        self.live = live_variables(cfg, self.globals)
        self.reaching_at = self._reaching_at()
        self.defs_in_loop: dict[Operand, list[int]] = {}
        for position in self.positions:
            for variable in definitions(quads[position], self.globals):
                self.defs_in_loop.setdefault(variable, []).append(position)
        self.exits = [(b, s) for b in sorted(loop.body) for s in cfg.successors[b]
                      if s not in loop.body]
        self.latches = [b for b in sorted(loop.body) if loop.header in cfg.successors[b]]

    def _reaching_at(self) -> dict[int, set]:
        solution = reaching_definitions(self.cfg, self.quads, self.globals)
        found = {}
        for block in self.cfg.blocks:
            current = set(solution.inn[block.index])
            for offset, quad in enumerate(block.quads):
                position = block.start + offset
                found[position] = current
                current = step_reaching(current, position, quad, self.globals)
        return found

    def block_name(self, position: int) -> str:
        """The Step 1 name of the block holding quads[position]."""
        return self.names.name(self.quads, position)

    def header_text(self) -> str:
        """`loop with header B2 (L1)`, in Step 1 numbering."""
        header = self.cfg.blocks[self.loop.header]
        return f"loop with header {self.block_name(header.start)} ({header.label})"

    # --- the header's test and the first pass of the loop ---

    def header_test(self) -> HeaderTest | None:
        """The relation `left relation right` under which the body runs, read from the
        conditional jump that ends the header (one successor inside, one outside)."""
        header = self.cfg.blocks[self.loop.header]
        position = header.start + len(header.quads) - 1
        quad = self.quads[position]
        if not (quad.op.startswith("if") and quad.op[2:] in RELATIONAL):
            return None
        targets = [b.index for b in self.cfg.blocks if b.label == quad.result.text]
        following = header.index + 1
        if not targets or following >= len(self.cfg.blocks):
            return None
        jump_in = targets[0] in self.loop.body
        falls_in = following in self.loop.body
        if jump_in == falls_in:
            return None
        relation = quad.op[2:] if jump_in else NEGATED[quad.op[2:]]
        body_block = targets[0] if jump_in else following
        return HeaderTest(position, relation, quad.arg1, quad.arg2, body_block)

    def entry_constant(self, operand: Operand, position: int) -> object:
        """The constant an operand has at `position` when the loop is entered (only the
        definitions from outside the loop count), or None if it is not known."""
        if operand.kind == "const":
            return operand.value
        outside = [d for d in self.reaching_at[position]
                   if d[1] == operand and d[0] not in self.inside]
        if len(outside) != 1 or outside[0][0] < 0:
            return None
        definition = self.quads[outside[0][0]]
        if definition.op == "copy" and definition.arg1.kind == "const":
            return definition.arg1.value
        return None

    def runs_at_least_once(self) -> bool:
        """Is the header's test true when the loop is entered (`i = 1` ... `i <= 1000`)?"""
        test = self.header_test()
        if test is None:
            return False
        left = self.entry_constant(test.left, test.position)
        right = self.entry_constant(test.right, test.position)
        if left is None or right is None:
            return False
        try:
            return bool(ops.binary(test.relation, left, right))
        except ops.VoyageRuntimeError:
            return False

    def quiet_before(self, position: int) -> bool:
        """Does nothing visible (output, input, a call, a store, another possible error)
        happen in the loop before `position`? Then raising an error at the preheader
        instead shows exactly the same output."""
        header_start = self.cfg.blocks[self.loop.header].start
        if any(p < header_start for p in self.positions):
            return False                       # a loop block placed before its header
        return all(self.quads[p].op in QUIET_OPS and not can_raise(self.quads[p])
                   for p in self.positions if p < position)

    def runs_in_first_pass(self, block: int) -> bool:
        """Is the block executed in the loop's first pass, every time the loop is
        entered? (The loop runs at least once, and the block dominates every latch and
        every exit except the header's own test.)"""
        if not self.runs_at_least_once():
            return False
        tails = self.latches + [tail for tail, _ in self.exits if tail != self.loop.header]
        return all(block in self.dom[tail] for tail in tails)

    # --- loop-invariant code motion ---

    def _operand_invariant(self, operand: Operand, position: int, invariant: set[int]) -> bool:
        if operand.kind == "const":
            return True
        reaching = [d for d in self.reaching_at[position] if d[1] == operand]
        inside = [d for d in reaching if d[0] in self.inside]
        if not inside:
            return True
        return len(reaching) == 1 and inside[0][0] in invariant

    def invariant_positions(self) -> list[int]:
        """Detecting loop-invariant computations: mark until nothing new is marked. A
        copy of an invariant value (`a = 5`) counts too."""
        marked: list[int] = []
        changed = True
        while changed:
            changed = False
            for position in self.positions:
                quad = self.quads[position]
                if position in marked or quad.op not in PURE_OPS | {"copy"}:
                    continue
                if quad.result.kind not in ("temp", "local"):
                    continue
                operands = [o for o in (quad.arg1, quad.arg2) if o is not None]
                if all(self._operand_invariant(o, position, set(marked)) for o in operands):
                    marked.append(position)
                    changed = True
        return sorted(marked)

    def movable(self, invariant: list[int]) -> list[int]:
        """An invariant instruction moves to the preheader when its result has no other
        definition in the loop and is not used in the loop before it (not live on entry
        to the header), and
          - a copy (`a = 5`): its block dominates every loop exit;
          - otherwise: its block dominates every exit, or its result is dead after the
            loop; and if it can raise an error (`y / z`), the loop surely reaches it in
            its first pass with nothing visible happening before it."""
        moved: list[int] = []
        header_live = self.live.inn[self.loop.header]
        for position in invariant:
            quad = self.quads[position]
            target = quad.result
            if len(self.defs_in_loop.get(target, [])) != 1 or target in header_live:
                continue
            block = self.block_of[position]
            dominates_exits = all(block in self.dom[tail] for tail, _ in self.exits)
            dead_after = all(target not in self.live.inn[after] for _, after in self.exits)
            if quad.op == "copy":
                allowed = dominates_exits
            else:
                allowed = dominates_exits or dead_after
                if can_raise(quad):
                    reached = dominates_exits or self.runs_in_first_pass(block)
                    allowed = allowed and reached and self.quiet_before(position)
            if not allowed:
                continue
            operands = [o for o in (quad.arg1, quad.arg2) if o is not None and o.kind != "const"]
            defined_inside = [d[0] for o in operands for d in self.reaching_at[position]
                              if d[1] == o and d[0] in self.inside]
            if all(d in moved for d in defined_inside):
                moved.append(position)
        return moved

    def invariance_reason(self, position: int, moved: list[int]) -> str:
        """Why the instruction is invariant, in the lecture's words."""
        quad = self.quads[position]
        names = [o.text for o in (quad.arg1, quad.arg2) if o is not None and o.kind != "const"]
        outside = [n for n in names if not any(self.quads[p].result is not None
                                               and self.quads[p].result.text == n for p in moved)]
        computed = [n for n in names if n not in outside]
        parts = []
        if outside:
            noun = "operand" if len(outside) == 1 else "operands"
            verb = "is" if len(outside) == 1 else "are"
            parts.append(f"{noun} {', '.join(outside)} {verb} not assigned in the loop")
        if computed:
            parts.append(f"{', '.join(computed)} is loop-invariant")
        return "; ".join(parts) or "its operands are constants"

    # --- induction variables ---

    def induction_variables(self) -> dict[Operand, list[tuple[int, int]]]:
        """Basic induction variables: every definition in the loop is i = i + c."""
        found = {}
        for variable, positions in sorted(self.defs_in_loop.items(), key=lambda v: v[0].text):
            if variable.kind not in ("temp", "local"):
                continue
            steps = [(p, increment(self.quads[p], variable)) for p in positions]
            if all(step is not None for _, step in steps):
                found[variable] = steps
        return found

    def derived(self, basic: dict, moved: list[int]) -> list[tuple[int, Operand, int]]:
        """(position, i, k) for each derived induction variable t = i * k (or k * i)
        that can be strength-reduced."""
        found = []
        header_live = self.live.inn[self.loop.header]
        for position in self.positions:
            quad = self.quads[position]
            target = quad.result
            if position in moved or quad.op != "*" or target.kind not in ("temp", "local"):
                continue
            if target in basic or target in header_live or len(self.defs_in_loop[target]) != 1:
                continue
            for iv, factor in ((quad.arg1, quad.arg2), (quad.arg2, quad.arg1)):
                if iv in basic and is_int_constant(factor):
                    found.append((position, iv, factor.value))
                    break
        return found
