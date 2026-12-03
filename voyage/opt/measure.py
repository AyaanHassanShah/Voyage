"""Step 4 statistics: "improve efficiency by a measurable amount" (Lectures 13-14).

PDF phase: Phase 6 (code optimization; comparison of original and optimized code).
Concept: measuring an optimization: static size (TAC statements) and dynamic cost (TAC
statements executed on the program's real input), before and after.

The executed counts come from running the TAC interpreter on the original and on the
optimized program with the same input text and a discarded output (the program's own
output is printed once, by the VM). A run-time error ends a count where it happens (it
happens at the same point in both); a count over the step limit gives no number.
Numbers are centred in their columns, as in the lecture's style of table.
"""

import io
from dataclasses import dataclass

from voyage import ops
from voyage.ir.tac import TACProgram
from voyage.ir.tac_interp import TACInterpreter, TacStepLimit
from voyage.opt.defuse import instruction_count
from voyage.opt.pipeline import OptimizationResult

NOT_MEASURED = "(run the program to measure)"
NEGATIVE_NOTE = ("Negative: the selected passes add initialisation code; the full pipeline "
                 "removes it with copy propagation and dead code elimination.")


@dataclass
class Executed:
    before: int | None
    after: int | None


def count_executed(program: TACProgram, input_text: str,
                   step_limit: int | None = None) -> int | None:
    """TAC statements executed by one run (None if it went over the step limit)."""
    interpreter = TACInterpreter(program, io.StringIO(input_text), io.StringIO())
    interpreter.step_limit = step_limit
    try:
        interpreter.run()
    except ops.VoyageRuntimeError:
        pass                      # counted up to the error, the same in both versions
    except TacStepLimit:
        return None
    return interpreter.executed


def measure(result: OptimizationResult, input_text: str,
            step_limit: int | None = None) -> Executed:
    return Executed(count_executed(result.original, input_text, step_limit),
                    count_executed(result.optimized, input_text, step_limit))


def statistics_table(rows: list[tuple[str, int, int]]) -> list[str]:
    """`| Measure | Before | After | Saved |` with the numbers centred, and a note under it
    when something got bigger (Saved below zero)."""
    headers = ["Measure", "Before", "After", "Saved"]
    cells = [[label, str(before), str(after), str(before - after)] for label, before, after in rows]
    widths = [max(len(row[i]) for row in [headers] + cells) for i in range(4)]
    lines = []
    for row in [headers] + cells:
        shown = [row[0].ljust(widths[0])] + [row[i].center(widths[i]) for i in range(1, 4)]
        lines.append("| " + " | ".join(shown) + " |")
    if any(after > before for _, before, after in rows):
        lines.append(NEGATIVE_NOTE)
    return lines


def function_statistics(result: OptimizationResult, index: int) -> list[str]:
    before = instruction_count(result.original.functions[index].quads)
    after = instruction_count(result.optimized.functions[index].quads)
    return statistics_table([("TAC statements", before, after)])


def program_statistics(result: OptimizationResult, executed: Executed | None) -> list[str]:
    before = sum(instruction_count(f.quads) for f in result.original.functions)
    after = sum(instruction_count(f.quads) for f in result.optimized.functions)
    rows = [("TAC statements", before, after)]
    note = []
    if executed is None:
        note = [f"TAC statements executed (this input): {NOT_MEASURED}"]
    elif executed.before is None or executed.after is None:
        note = ["TAC statements executed (this input): (stopped by the step limit)"]
    else:
        rows.append(("TAC statements executed (this input)", executed.before, executed.after))
    return statistics_table(rows) + note
