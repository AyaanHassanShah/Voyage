"""The code generator: from (optimized) TAC to target code, peephole optimization, the
program image for the VM, and the `--asm` listing with costs.

PDF phase: Phase 7 (target code generation; instruction cost calculation) and the
machine-dependent optimization of Phase 6.
Concept: the phases of the code generator (Dragon Book 8.1): order the evaluation
(Sethi-Ullman, dag_codegen.py), select instructions and allocate registers (select.py,
regalloc.py), then improve the result with a peephole optimizer (peephole.py).

The program image starts with the entry code: the global initialization, `CALL launch, 0`
and `HALT` (the exit code is in R0). Then come the functions, each starting with a label
of its (mangled) name. Every function's frame layout comes from the variables its code
mentions, so it does not depend on `alloc` instructions the optimizer removed.
"""

from dataclasses import dataclass, field, replace

from voyage.backend.cost import cost_text, total_cost
from voyage.backend.dag_codegen import TreeNote, order_for_codegen
from voyage.backend.isa import Instr, imm, label_ref
from voyage.backend.peephole import peephole
from voyage.backend.select import InstructionSelector
from voyage.backend.target_tables import (
    TemporaryRow, format_selection, format_temporaries, selection_rows, temporary_rows,
)
from voyage.backend.vm import TargetImage
from voyage.ir.tac import Operand, TACProgram


@dataclass
class TargetFunction:
    name: str
    params: list[Operand]
    layout: dict[Operand, int]
    code: list[Instr]
    trees: list[TreeNote] = field(default_factory=list)
    peephole_changes: list[str] = field(default_factory=list)
    # What the code generator decided (for the code before peephole optimization).
    selection: list[list[str]] = field(default_factory=list)
    temporaries: list[TemporaryRow] = field(default_factory=list)


def _target_function(selector: InstructionSelector, params: list[Operand], code: list[Instr],
                     trees: list[TreeNote]) -> TargetFunction:
    return TargetFunction(selector.name, params, selector.layout, code, trees, [],
                          selection_rows(selector.emitted, code),
                          temporary_rows(selector.temp_events, code))


@dataclass
class TargetProgram:
    registers: int
    entry: TargetFunction
    functions: list[TargetFunction]

    def all_functions(self) -> list[TargetFunction]:
        return [self.entry] + self.functions

    def image(self) -> TargetImage:
        code = [instr for func in self.all_functions() for instr in func.code]
        sizes = {func.name: len(func.layout) for func in self.all_functions()}
        return TargetImage(code, sizes)

    def cost(self) -> int:
        return sum(total_cost(func.code) for func in self.all_functions())


def generate_target(tac: TACProgram, registers: int) -> TargetProgram:
    """Target code before peephole optimization."""
    selector = InstructionSelector("<entry>", [], tac.globals, registers)
    entry_code = selector.generate()
    entry_code += [Instr("CALL", [label_ref("launch"), imm(0, "0")], comment="call launch"),
                   Instr("HALT", [])]
    # Global initializers may use temporaries; they live in the entry frame.
    entry = _target_function(selector, [], entry_code, [])
    functions = []
    for func in tac.functions:
        ordered, trees = order_for_codegen(func.quads)
        selector = InstructionSelector(func.name, func.params, ordered, registers)
        code = selector.generate()
        functions.append(_target_function(selector, func.params, code, trees))
    return TargetProgram(registers, entry, functions)


def optimize_target(program: TargetProgram) -> TargetProgram:
    """Apply the peephole optimizer to every function."""
    def improved(func: TargetFunction) -> TargetFunction:
        code, changes = peephole(func.code)
        return replace(func, code=code, peephole_changes=changes)
    return TargetProgram(program.registers, improved(program.entry),
                         [improved(func) for func in program.functions])


INSTRUCTION_WIDTH = 40   # the cost column starts here; the % comments follow, aligned
COST_WIDTH = 18          # "cost " plus the longest breakdown, `3 (1 + c(R) + #c)`


def format_code(func: TargetFunction) -> list[str]:
    """One line per instruction: its number (labels are not counted), the instruction,
    its cost with the breakdown of Lecture 15's formula (`cost 2 (1 + M)`), and a `%`
    comment as in the lecture's target code (`% while (x < limit)`, `% load a`)."""
    lines = []
    comment_column = INSTRUCTION_WIDTH + len(" cost ") + COST_WIDTH
    number = 0
    for instr in func.code:
        if instr.is_label:
            # A label carries a comment only for a do-while body (`% do`).
            if instr.shown_comment:
                lines.append(f"{instr.text():<{comment_column}}% {instr.shown_comment}")
            else:
                lines.append(instr.text())
            continue
        number += 1
        text = f"{number:>4}  {instr.op:<6} " + ", ".join(o.text for o in instr.operands)
        line = f"{text.rstrip():<{INSTRUCTION_WIDTH}} cost {cost_text(instr):<{COST_WIDTH}}"
        if instr.shown_comment:
            line += f"% {instr.shown_comment}"
        lines.append(line.rstrip())
    return lines


def format_function_header(func: TargetFunction) -> list[str]:
    if func.name == "<entry>":
        temporaries = ", ".join(f"{var.text}={slot}(FP)" for var, slot in func.layout.items())
        suffix = f"; frame {temporaries}" if temporaries else ""
        return [f"<entry>: global initialization, then CALL launch and HALT{suffix}"]
    slots = ", ".join(f"{var.text}={slot}(FP)" for var, slot in func.layout.items())
    lines = [f"function {func.name}: frame {slots or '(empty)'}"]
    for tree in func.trees:
        lines.append(f"  Sethi-Ullman: tree of '{tree.root}' needs {tree.label} register(s):")
        lines += [f"    {line}" for line in tree.tree]
        lines.append(f"    evaluation order (larger subtree first): {'; '.join(tree.order)}")
    return lines


def code_generator_tables(func: TargetFunction, registers: int) -> list[str]:
    """Instruction selection and register assignment of temporaries (Lecture 15)."""
    lines = ["  instruction selection (one row per kind of TAC statement):"]
    lines += [f"    {line}" for line in format_selection(func.selection)]
    lines.append("  register assignment of temporaries:")
    lines += [f"    {line}" for line in format_temporaries(func.temporaries, registers)]
    return lines


def format_program(program: TargetProgram, details: bool = False) -> list[str]:
    """Every function's header and code; with `details` also the code generator's
    tables (they describe the code before peephole optimization)."""
    lines: list[str] = []
    for func in program.all_functions():
        lines += format_function_header(func) + format_code(func)
        if details and func.selection:
            lines += code_generator_tables(func, program.registers)
        lines.append("")
    return lines


def format_asm(before: TargetProgram, after: TargetProgram) -> list[str]:
    """The `--asm` section: code and cost before and after peephole optimization."""
    lines = [f"target code before peephole optimization ({before.registers} registers; "
             "cost = 1 + added cost of each operand: M, c(R), #c add 1, R adds 0)"]
    lines += format_program(before, details=True)
    lines.append(f"total cost: {before.cost()}")
    lines += ["", "peephole changes:"]
    changes = [f"  {func.name}: {change}" for func in after.all_functions()
               for change in func.peephole_changes]
    lines += changes or ["  (none)"]
    lines += ["", "target code after peephole optimization"]
    lines += format_program(after)
    saved = before.cost() - after.cost()
    lines.append(f"total cost: {after.cost()} (before {before.cost()}, saved {saved})")
    return lines
