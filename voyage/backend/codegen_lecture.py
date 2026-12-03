"""The Lecture 15 sections of chapter 7: the code generator's tasks and design issues,
the lecture machine, addressing modes and costs, and the lecture's examples compiled by
Voyage.

PDF phase: Phase 7 (target code generation; instruction cost calculation).
Concept: Lecture 15, "Code generation": input and output of the code generator, its
three tasks (instruction selection, register allocation and assignment, instruction
ordering), the issues in its design, and instruction cost = 1 + the added cost of the
operands' addressing modes. Every cost and listing is computed, not typed in.
"""

from voyage.backend.codegen import (
    TargetFunction, TargetProgram, format_code, format_function_header, generate_target,
)
from voyage.backend.cost import MODES, cost_text, operand_form, total_cost
from voyage.backend.target_tables import format_selection, format_temporaries
from voyage.ir.tac_chapter import compile_to_tac

# The lecture's cost examples, with the operation each one performs.
LECTURE_COSTS = [
    ("MOV R0,R1", "contents(R0) into R1"),
    ("MOV R0,M", "contents(R0) into M"),
    ("MOV M,R0", "contents(M) into R0"),
    ("MOV 4(R0),M", "contents(4+contents(R0)) into M"),
    ("MOV *4(R0),M", "contents(contents(4+contents(R0))) into M"),
    ("MOV #1,R0", "1 into R0"),
    ("ADD 4(R0),*12(R1)",
     "add contents(4+contents(R0)) to the value at contents(12+contents(R1))"),
]

# The lecture's examples, written in Voyage (a, b and c are read with `listen`).
EXAMPLE_T1 = ("launch\n  int a.\n  int b.\n  listen a.\n  listen b.\n  int t1 = a + b.\n"
              "  beam t1.\nhalt\n")
EXAMPLE_XY = ("launch\n  int a.\n  int b.\n  int c.\n  listen a.\n  listen b.\n  listen c.\n"
              "  int x = a + b.\n  int y = x * c.\n  beam x, y.\nhalt\n")

ISSUES = [
    ("Input", "the optimized TAC of each function plus the symbol information it carries "
     "(types, frame slots); syntax and semantic errors stop the compiler before this phase"),
    ("Target program", "assembly for Voyage's VM, simulated, not native"),
    ("Memory management", "frame offsets for names (`2(FP)`), globals by name, "
     "label → instruction index resolved before the VM runs"),
    ("Instruction selection", "one template per TAC statement (`select.py`), constants as "
     "literals, the instruction-selection table in `--asm`"),
    ("Register allocation", "register and address descriptors with getReg inside each basic "
     "block (`regalloc.py`); `--regs N` (2 to 8)"),
    ("Evaluation order", "Sethi-Ullman labels order each block's expression trees "
     "(`dag_codegen.py`), larger subtree first"),
    ("Approach", "the simple code generator of the Dragon Book (8.6) followed by a peephole "
     "optimizer"),
]

CHECKLIST = [
    ("Designed target instruction set", "7.2", "`python voy.py prog.voy --asm`"),
    ("Instruction selection", "7.5", "`--asm` (instruction selection table)"),
    ("Instruction cost calculation", "7.4", "`--asm` (cost column `cost 2 (1 + M)`)"),
    ("Register allocation", "7.6", "`--asm --regs 2` (spills)"),
    ("Assigning registers to temporary variables", "7.6",
     "`--asm` (register assignment of temporaries)"),
    ("DAG-based code generation", "7.7", "`--asm` (Sethi-Ullman trees in the header)"),
    ("Executable or simulated target instructions", "7.11", "`python voy.py prog.voy` (VM)"),
]


def code_generator_section() -> list[str]:
    lines = [
        "**Lecture 15.** The code generator takes the intermediate representation (TAC or",
        "a DAG) plus the symbol table, after syntax and semantic errors were caught, and",
        "produces an equivalent target program: absolute machine code, relocatable machine",
        "code or assembly. Its three tasks:", "",
        "- *instruction selection*: choose target instructions for each IR statement;",
        "- *register allocation and assignment*: decide which values live in which registers;",
        "- *instruction ordering*: decide the order of execution.", "",
        "Issues in its design, and how Voyage handles each:", "",
    ]
    lines += [f"- **{issue}**: {how}." for issue, how in ISSUES]
    lines += ["", "Where each Phase 7 requirement of the project PDF is shown:", "",
              "| PDF requirement | Section | Command |", "|---|---|---|"]
    lines += [f"| {need} | {section} | {command} |" for need, section, command in CHECKLIST]
    return lines + [""]


def _first_examples(program: TargetProgram) -> dict[str, str]:
    """Lecture form -> the first instruction of the program with an operand of it."""
    found: dict[str, str] = {}
    for func in program.all_functions():
        for instr in func.code:
            if instr.is_label:
                continue
            for operand in instr.operands:
                form = operand_form(operand)
                if form and form not in found:
                    found[form] = f"`{instr.text()}` (`{operand.text}`)"
    return found


def addressing_section(sample: TargetProgram) -> list[str]:
    examples = _first_examples(sample)
    lines = ["The lecture's addressing modes, their added cost, and Voyage's operands:", "",
             "| Mode | Form | Address | Added cost | In Voyage (example from sample.voy) |",
             "|---|---|---|---|---|"]
    for name, form, address, added in MODES:
        shown = examples.get(form, "not used")
        lines.append(f"| {name} | `{form}` | {address} | {added} | {shown} |")
    lines += [
        "",
        "Voyage uses four modes: absolute (globals such as `limit`, and labels and function",
        "names), register, indexed (frame slots `2(FP)` = offset 2 from the frame pointer,",
        "and array elements `a(R1)` = array a at the byte offset in R1) and literal. It does",
        "not need the two indirect modes: a variable's address is always known as a frame",
        "offset or a global name, and arrays are reached with an index register, so no",
        "value is used as an address of an address. The cost formula is the same either way.",
        "",
        "**Two or three addresses.** The lecture machine has two-address instructions",
        "`op source, destination` (`ADD R0, R1` adds R0 to R1). Voyage's instruction set is",
        "its own design, as the project asks: three-address `OP Rd, Rs, src` (`ADD R0, R0, R1`),",
        "which matches TAC (`x = y op z`) one to one and keeps y when x is a different",
        "register. `LD`/`ST` move between memory and registers like the lecture's `MOV M,R0`",
        "and `MOV R0,M`. Costs use the lecture's formula in both forms.", "",
    ]
    return lines


def cost_section(sample: TargetProgram) -> list[str]:
    lines = ["**Instruction cost = 1 + the added cost of each operand**: the instruction's",
             "length in words. Fetching an instruction costs more than executing it, so",
             "shorter instructions are better. The lecture's examples, computed by",
             "`voyage/backend/cost.py` (`instruction_cost` reads the lecture's syntax too):", "",
             "| Instruction | Operation | Cost |", "|---|---|---|"]
    for text, operation in LECTURE_COSTS:
        lines.append(f"| `{text}` | {operation} | {cost_text(text)} |")
    lines += ["", "Voyage instructions from sample.voy, one per kind of operand, with the cost",
              "breakdown `--asm` prints:", "", "| Instruction | Cost |", "|---|---|"]
    shown: set[str] = set()
    for func in sample.all_functions():
        for instr in func.code:
            key = cost_text(instr)
            if not instr.is_label and key not in shown and len(shown) < 8:
                shown.add(key)
                lines.append(f"| `{instr.text()}` | {key} |")
    return lines + [""]


def _launch(program: TargetProgram) -> TargetFunction:
    return [func for func in program.functions if func.name == "launch"][0]


def _listing(func: TargetFunction, registers: int) -> list[str]:
    lines = ["```"] + format_function_header(func) + format_code(func)
    lines += ["", "instruction selection:"] + format_selection(func.selection)
    lines += ["", "register assignment of temporaries:"]
    return lines + format_temporaries(func.temporaries, registers) + ["```", ""]


def lecture_examples_section() -> list[str]:
    first = _launch(generate_target(compile_to_tac(EXAMPLE_T1), 4))
    second = _launch(generate_target(compile_to_tac(EXAMPLE_XY), 4))
    lines = ["The lecture's `t1 = a + b`, with a and b read by `listen` (TAC as generated,",
             "4 registers; the defaults `a = 0`, `b = 0` come from the declarations):", "",
             "```"] + EXAMPLE_T1.rstrip("\n").split("\n") + ["```", ""]
    lines += _listing(first, 4)
    lines += [f"Total cost of `launch`: {total_cost(first.code)}.", ""]
    lines += ["**Instruction ordering**, the lecture's `x = a + b; y = x * c`:", "", "```"]
    lines += EXAMPLE_XY.rstrip("\n").split("\n") + ["```", ""] + _listing(second, 4)
    lines += ["The `ADD` leaves x = a + b in a register (`x = T1` only gives T1's register a",
              "second name), so `y = x * c` multiplies that register directly: there is no",
              "`LD` of x, because the address descriptor says x's current value is in a",
              "register and memory is out of date until a store is needed. Computing x first",
              "and using it at once keeps it in a register; evaluating `y` before `x` would be",
              "impossible (y needs x), and putting other work between them could force x out",
              f"to memory. Total cost of `launch`: {total_cost(second.code)}.", ""]
    return lines
