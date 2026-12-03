"""The optimization pipeline: runs the passes in a fixed order until nothing changes, and
prints the detailed before/after report of `--opt-detail`.

PDF phase: Phase 6 (code optimization; comparison of original and optimized code).
Concept: an optimizer organized as a sequence of passes repeated to a fixed point, since
one transformation exposes opportunities for another (Dragon Book 9.1).

Each function is optimized separately (global initialization is left as it is). In every
round the passes run in this order: flow of control (jump over jump), constant folding,
constant propagation, copy propagation, algebraic simplification, strength reduction,
DAG local optimization, common subexpression elimination, unreachable code elimination,
dead-code elimination, then the loop techniques: loop-invariant code motion, strength
reduction of induction variables, induction variable elimination. Rounds repeat until a
whole round changes nothing, with a cap. Every pass run that changed something is
recorded with its change list and the function's code afterwards, and a statistics
table compares instruction counts.
"""

from dataclasses import dataclass
from typing import Callable

from voyage.ir.tac import TACFunction, TACProgram, format_listing
from voyage.opt import dag_opt
from voyage.opt.block_names import BlockNames
from voyage.opt.dag_opt import format_block_dags
from voyage.opt.defuse import instruction_count
from voyage.opt.passes import (
    algebraic, constant_folding, constant_propagation, copy_propagation, cse, dead_code,
    flow_control, iv_elim, loop_motion, strength,
)
from voyage.opt.rewrite import PassResult, carry_marks

PASSES: list[tuple[str, Callable[[list], PassResult]]] = [
    ("flow of control: jump over jump", flow_control.run),
    ("constant folding", constant_folding.run),
    ("constant propagation", constant_propagation.run),
    ("copy propagation", copy_propagation.run),
    ("algebraic simplification", algebraic.run),
    ("strength reduction", strength.run),
    ("DAG local optimization", dag_opt.run),
    ("common subexpression elimination", cse.run),
    ("unreachable code elimination", dead_code.run_unreachable),
    ("dead-code elimination", dead_code.run_dead),
    ("loop-invariant code motion", loop_motion.run_licm),
    ("strength reduction of induction variables", loop_motion.run_strength),
    ("induction variable elimination", iv_elim.run),
]
PASS_NAMES = [name for name, _ in PASSES]
FLOW_PASS = "flow of control: jump over jump"
LOOP_PASSES = {"loop-invariant code motion", "strength reduction of induction variables",
               "induction variable elimination"}
MAX_ROUNDS = 20


@dataclass
class PassRun:
    round: int
    pass_name: str
    function: str
    before: int              # instruction counts (labels and markers not counted)
    after: int
    changes: list[str]
    code_after: TACFunction


@dataclass
class OptimizationResult:
    original: TACProgram
    optimized: TACProgram
    runs: list[PassRun]
    only: set[str] | None = None     # the passes --opt-only selected (None: all)

    def passes_that_changed(self) -> set[str]:
        return {run.pass_name for run in self.runs}


def optimize_function(func: TACFunction, only: set[str] | None = None,
                      once: bool = False) -> tuple[TACFunction, list[PassRun]]:
    """Run the passes (only those named in `only`, if given) in pipeline order, round
    after round until nothing changes. With `once` (--opt-only) there is one round, in
    which each selected pass repeats until it changes nothing (a loop pass changes one
    loop per run, so this reaches every loop)."""
    quads = func.quads
    runs: list[PassRun] = []
    # Reports name blocks as Step 1 shows the code the passes start from: the code after
    # the flow-of-control pass when it changed something, otherwise the code as generated.
    names = BlockNames(quads)
    for round_number in range(1, MAX_ROUNDS + 1):
        changed = False
        for name, run in PASSES:
            if only is not None and name not in only:
                continue
            for _ in range(MAX_ROUNDS if once else 1):
                new_quads, changes = _run_pass(name, run, quads, names)
                if not changes:
                    break
                changed = True
                after = TACFunction(func.name, func.params, new_quads)
                runs.append(PassRun(round_number, name, func.name, instruction_count(quads),
                                    instruction_count(new_quads), changes, after))
                quads = new_quads
                if name == FLOW_PASS and round_number == 1:
                    names = BlockNames(quads)
        if not changed or once:
            break
    return TACFunction(func.name, func.params, quads), runs


def _run_pass(name: str, run: Callable, quads: list, names: BlockNames) -> PassResult:
    """One pass run; loop passes also get the Step 1 block names for their notes."""
    if name in LOOP_PASSES:
        new_quads, changes = run(quads, names)
    else:
        new_quads, changes = run(quads)
    return carry_marks(quads, new_quads), changes   # keep every statement's % comment


def optimize_program(program: TACProgram, only: set[str] | None = None,
                     once: bool = False) -> OptimizationResult:
    functions = []
    runs: list[PassRun] = []
    for func in program.functions:
        optimized, function_runs = optimize_function(func, only, once)
        functions.append(optimized)
        runs += function_runs
    return OptimizationResult(program, TACProgram(program.globals, functions), runs, only)


def _function_listing(func: TACFunction) -> list[str]:
    return [func.header()] + [f"{n:>4}  {q.text()}" for n, q in enumerate(func.quads, start=1)]


def statistics(result: OptimizationResult) -> list[str]:
    """Instruction counts per pass run, then per function and in total."""
    header = ("round", "function", "pass", "changes", "before", "after")
    rows = [header] + [(str(r.round), r.function, r.pass_name, str(len(r.changes)),
                        str(r.before), str(r.after)) for r in result.runs]
    widths = [max(len(row[i]) for row in rows) for i in range(len(header))]
    lines = ["  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip()
             for row in rows]
    lines.append("")
    total_before = total_after = 0
    for original, optimized in zip(result.original.functions, result.optimized.functions):
        before = instruction_count(original.quads)
        after = instruction_count(optimized.quads)
        total_before += before
        total_after += after
        lines.append(f"{original.name}: {before} -> {after} instructions")
    lines.append(f"total: {total_before} -> {total_after} instructions")
    return lines


def format_optimization(result: OptimizationResult) -> list[str]:
    """The `--opt` section."""
    lines = ["original TAC"] + format_listing(result.original)
    lines += ["", "basic-block DAGs of the original TAC (each node labelled with the names "
                  "attached to it)"]
    for func in result.original.functions:
        lines += format_block_dags(func.name, func.quads)
    for run in result.runs:
        lines += ["", f"round {run.round}, {run.pass_name}, function {run.function}: "
                      f"{len(run.changes)} change(s), {run.before} -> {run.after} instructions"]
        lines += [f"  {change}" for change in run.changes]
        lines += ["  code after this pass:"]
        lines += [f"  {line}" for line in _function_listing(run.code_after)]
    lines += ["", "optimized TAC"] + format_listing(result.optimized)
    lines += ["", "statistics"] + statistics(result)
    return lines
