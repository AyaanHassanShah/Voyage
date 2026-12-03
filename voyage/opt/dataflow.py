"""A generic iterative data-flow solver and the four analyses the optimizer uses.

PDF phase: Phase 6 (global optimization using data flow across the CFG).
Concept: the iterative algorithm for data-flow problems (Dragon Book 9.2 and 9.3):
reaching definitions, live variables, available expressions, and available copies.

Each problem gives every block a GEN and a KILL set and a meet operator (union for
"some path" problems, intersection for "all paths" problems). Forward problems compute
OUT[B] = GEN[B] + (IN[B] - KILL[B]) with IN[B] = meet of OUT[P] over the predecessors;
backward problems do the same against the flow. The solver starts from the right initial
values and sweeps over the blocks until nothing changes. The passes then walk each block
instruction by instruction from IN[B] to find the facts at every single instruction.
"""

from dataclasses import dataclass
from typing import Callable

from voyage.ir.tac import Operand, Quad
from voyage.opt.cfg import CFG
from voyage.opt.defuse import definitions, expression_key, uses


@dataclass
class Solution:
    inn: list[set]
    out: list[set]


def solve(cfg: CFG, forward: bool, gen: list[set], kill: list[set], union: bool,
          boundary: set, universe: set) -> Solution:
    """Iterate to a fixed point. `boundary` is the value at the entry (forward) or exits
    (backward); `universe` is the start value for intersection problems."""
    count = len(cfg.blocks)
    start = set() if union else set(universe)
    inn = [set(start) for _ in range(count)]
    out = [set(start) for _ in range(count)]
    order = list(range(count)) if forward else list(reversed(range(count)))
    changed = True
    while changed:
        changed = False
        for block in order:
            neighbours = cfg.predecessors[block] if forward else cfg.successors[block]
            if not neighbours:
                merged = set(boundary)
            else:
                sources = [(out if forward else inn)[n] for n in neighbours]
                merged = set(sources[0])
                for source in sources[1:]:
                    merged = merged | source if union else merged & source
            result = gen[block] | (merged - kill[block])
            if forward:
                if merged != inn[block] or result != out[block]:
                    inn[block], out[block] = merged, result
                    changed = True
            elif merged != out[block] or result != inn[block]:
                out[block], inn[block] = merged, result
                changed = True
    return Solution(inn, out)


# --- reaching definitions ---------------------------------------------------------------
# A definition is (position, variable); position -1 stands for "the value the variable
# had when the function started" (parameters, globals), which is never a known constant.

def definition_sets(cfg: CFG, globals_: set[Operand]) -> tuple[list[set], list[set], set]:
    every: set = set()
    per_quad: dict[int, list[tuple[int, Operand]]] = {}
    for block in cfg.blocks:
        for offset, quad in enumerate(block.quads):
            position = block.start + offset
            per_quad[position] = [(position, v) for v in definitions(quad, globals_)]
            every.update(per_quad[position])
    gen, kill = [], []
    for block in cfg.blocks:
        block_gen: set = set()
        block_kill: set = set()
        for offset, _ in enumerate(block.quads):
            for definition in per_quad[block.start + offset]:
                variable = definition[1]
                others = {d for d in every if d[1] == variable}
                block_kill |= others
                block_gen = {d for d in block_gen if d[1] != variable}
                block_gen.add(definition)
        gen.append(block_gen)
        kill.append(block_kill - block_gen)
    return gen, kill, every


def entry_definitions(quads: list[Quad], globals_: set[Operand]) -> set:
    variables = set(globals_)
    for quad in quads:
        variables.update(uses(quad, globals_))
    return {(-1, v) for v in variables}


def reaching_sets(cfg: CFG, quads: list[Quad],
                  globals_: set[Operand]) -> tuple[list[set], list[set], set]:
    """GEN, KILL per block and the entry definitions (the boundary)."""
    gen, kill, _ = definition_sets(cfg, globals_)
    boundary = entry_definitions(quads, globals_)
    # Every block's KILL must also remove the entry definitions of what it defines.
    for block_kill, block_gen in zip(kill, gen):
        block_kill |= {d for d in boundary if any(g[1] == d[1] for g in block_gen)}
    return gen, kill, boundary


def reaching_definitions(cfg: CFG, quads: list[Quad], globals_: set[Operand]) -> Solution:
    gen, kill, boundary = reaching_sets(cfg, quads, globals_)
    return solve(cfg, True, gen, kill, True, boundary, set())


def step_reaching(current: set, position: int, quad: Quad, globals_: set[Operand]) -> set:
    """The reaching definitions after one instruction, given those before it."""
    defined = definitions(quad, globals_)
    if not defined:
        return current
    kept = {d for d in current if d[1] not in defined}
    return kept | {(position, v) for v in defined}


# --- live variables ---------------------------------------------------------------------

def live_sets(cfg: CFG, globals_: set[Operand]) -> tuple[list[set], list[set]]:
    """USE (read before any write in the block) and DEF per block."""
    gen, kill = [], []
    for block in cfg.blocks:
        used: set = set()
        defined: set = set()
        for quad in block.quads:
            used |= {v for v in uses(quad, globals_) if v not in defined}
            defined |= set(definitions(quad, globals_))
        gen.append(used)
        kill.append(defined)
    return gen, kill


def live_variables(cfg: CFG, globals_: set[Operand]) -> Solution:
    gen, kill = live_sets(cfg, globals_)
    # Globals are live when the function returns (the caller may read them).
    return solve(cfg, False, gen, kill, True, set(globals_), set())


def step_live(live_after: set, quad: Quad, globals_: set[Operand]) -> set:
    """The live variables before an instruction, given those after it."""
    return (live_after - set(definitions(quad, globals_))) | set(uses(quad, globals_))


# --- available expressions and available copies -------------------------------------------

def _forward_must(cfg: CFG, step: Callable[[set, Quad], set], universe: set) -> Solution:
    gen, kill = must_sets(cfg, step, universe)
    return solve(cfg, True, gen, kill, False, set(), universe)


def must_sets(cfg: CFG, step: Callable[[set, Quad], set],
              universe: set) -> tuple[list[set], list[set]]:
    """GEN (facts true at the end of the block) and KILL per block for an all-paths
    forward problem (available expressions, available copies)."""
    gen, kill = [], []
    for block in cfg.blocks:
        available = set()
        killed = set()
        for quad in block.quads:
            after = step(available, quad)
            killed |= available - after
            # What the block kills is everything the instruction could invalidate.
            killed |= {f for f in universe if f not in step({f}, quad) and f not in after}
            available = after
        gen.append(available)
        kill.append(killed - available)
    return gen, kill


def expression_step(globals_: set[Operand]) -> Callable[[set, Quad], set]:
    def step(available: set, quad: Quad) -> set:
        defined = definitions(quad, globals_)
        result = set(available)
        key = expression_key(quad)
        if key is not None:
            result.add(key)
        return {e for e in result if e[1] not in defined and e[2] not in defined}
    return step


def available_expressions(cfg: CFG, quads: list[Quad], globals_: set[Operand]) -> Solution:
    universe = {expression_key(q) for q in quads if expression_key(q) is not None}
    return _forward_must(cfg, expression_step(globals_), universe)


def copy_step(globals_: set[Operand]) -> Callable[[set, Quad], set]:
    def step(available: set, quad: Quad) -> set:
        defined = definitions(quad, globals_)
        result = {c for c in available if c[0] not in defined and c[1] not in defined}
        if quad.op == "copy" and quad.arg1.is_variable and quad.arg1 != quad.result:
            result.add((quad.result, quad.arg1))
        return result
    return step


def available_copies(cfg: CFG, quads: list[Quad], globals_: set[Operand]) -> Solution:
    universe = {(q.result, q.arg1) for q in quads
                if q.op == "copy" and q.arg1.is_variable and q.arg1 != q.result}
    return _forward_must(cfg, copy_step(globals_), universe)
