"""Builds docs/report/07_codegen.md around Lecture 15: the code generator's tasks and
design issues, the target machine, addressing modes and costs, instruction selection,
register allocation and assignment of temporaries, Sethi-Ullman ordering, the lecture's
examples, peephole optimization and the VM, with examples from real compiler output.

PDF phase: Phase 7 (target code generation).
Concept: presentation; every listing and cost is produced by the real code generator.
"""

from pathlib import Path

from voyage.backend.codegen import (
    TargetFunction, code_generator_tables, format_code, format_function_header,
    generate_target, optimize_target,
)
from voyage.backend.codegen_lecture import (
    addressing_section, code_generator_section, cost_section, lecture_examples_section,
)
from voyage.backend.isa import OPCODES
from voyage.backend.peephole import CHARACTERISTICS
from voyage.backend.target_tables import format_selection
from voyage.ir.tac_chapter import compile_to_tac
from voyage.opt.pipeline import optimize_program

ROOT = Path(__file__).resolve().parents[2]

REGISTER_DEMO = ("launch\n  int a. int b. int c. int d.\n  listen a. listen b. listen c. "
                 "listen d.\n  beam (a + b) * (c + d).\nhalt\n")
SETHI_ULLMAN_DEMO = ("launch\n  int a. int b. int c. int d. int e. int f.\n"
                     "  beam a * b + (c - d) * (e - f).\nhalt\n")

TEMPLATES = [
    ("x = y op z", "LD Ry, y; LD Rz, z (if not in registers); OP Rx, Ry, Rz"),
    ("x = y op c", "OP Rx, Ry, #c (the constant is a literal)"),
    ("x = op y", "NEG/NOT/TO... Rx, Ry"),
    ("x = y", "no instruction if y is in a register: x joins y's register"),
    ("x = c", "MOV Rx, #c"),
    ("x = a[t]", "LD Rx, a(Rt)"),
    ("a[t] = y", "ST a(Rt), Ry"),
    ("boundscheck a, i", "CHK a, Ri"),
    ("x = size a", "LEN Rx, a"),
    ("if y relop z goto L", "store dirty live values; CMP Ry, Rz/#c; Bxx L"),
    ("goto L", "store dirty live values; BR L"),
    ("param y", "PUSH Ry (or PUSH #c, or PUSH a for an array)"),
    ("x = call f, n", "store dirty values still needed; CALL f, #n; x is in R0"),
    ("return y", "MOV R0, Ry; store dirty globals; RET"),
    ("read x : t", "IN Rx, t"),
    ("print y / println", "OUT Ry (or OUT #c) / OUTLN"),
    ("alloc a : t[n]", "ARRAY a, t[n] (scalars need no instruction)"),
]

COMMENTS = [
    "Like the instructor's target-code example (`mov a, R0   % Load a from stack`,",
    "`jmp .L1   % while (a != b)`, `leave   % Restore SP, BP`), every listing has a `%`",
    "comment column: the first instruction that computes something for a source",
    "statement shows the statement (`% while (x < limit)`, `% if (age < 0)`,",
    "`% s += a[i]`, `% switch (age)`, with `% switch test (age)` at the tests; a do-while",
    "shows `% do` on its body's label and `% while (c)` at its test). Stores that write",
    "back values of earlier statements keep `% store x`. Otherwise loads and stores",
    "show `% load a` / `% store x` (`(spill)` when getReg had to free a register), calls",
    "`% call fact`, returns `% return`, and a function's last `RET` (its epilogue, which",
    "pops the activation record) `% restore SP, BP`. Comments never change the",
    "instructions or their costs, and the VM ignores them. Instructions are numbered",
    "(labels are not counted) so that the register table can name live ranges.",
    "",
]

REGISTERS_TEXT = [
    "Inside each basic block the code generator keeps a register descriptor (which",
    "variables each register holds) and an address descriptor (where each variable's",
    "value is). `getReg` takes a register already holding the operand, else an empty",
    "one, else one whose values are safe (also in memory, or dead), else it spills: it",
    "stores the values found only in that register. Temporaries live in registers and",
    "are written to their frame slot only when spilled or needed in another block. Dirty",
    "values still needed are stored at the end of a block, before a jump and before a",
    "call. Every local and temporary the code mentions has a slot (the layout does not",
    "rely on `alloc` instructions, which the optimizer may remove).",
    "",
    "The block of `beam (a + b) * (c + d).` with four registers, and the register each",
    "temporary got (instruction numbers as in the listing):",
    "",
]

SETHI_ULLMAN_TEXT = [
    "In each block, the side-effect-free instructions that compute single-use",
    "temporaries form expression trees (the block's DAG without sharing). Each node is",
    "labelled with the number of registers needed to evaluate it: a left leaf needs 1, a",
    "right leaf 1 (0 for a constant, which becomes a literal); a node with children",
    "labelled l1, l2 needs max(l1, l2) if they differ, l1 + 1 if equal. The child with",
    "the larger label is evaluated first, while the fewest values are held. `--asm`",
    "prints every tree with more than one operator in the function header. For",
    "`a * b + (c - d) * (e - f)`:",
    "",
]

VM_TEXT = [
    "`voyage/backend/vm.py` executes the code (simulated target instructions): CALL f, n",
    "creates an activation record with f's frame size and moves the n pushed arguments",
    "into its first slots; RET returns to the instruction after the CALL. Labels are",
    "resolved to instruction indexes before it runs. The entry code runs the global",
    "initialization, calls `launch` and halts with the exit code in R0. Run-time errors",
    "(R401-R406) are reported with the source position stored in the instruction. Every",
    "test program prints the same output on the VM with and without the optimizer, and",
    "with 2 and 4 registers (`tests/compare_opt.py`).",
    "",
]


def _function(program, name: str) -> TargetFunction:
    for func in program.functions:
        if func.name == name:
            return func
    raise KeyError(name)


def _code_block(func: TargetFunction) -> list[str]:
    return ["```"] + format_function_header(func) + format_code(func) + ["```", ""]


def _tables_block(func: TargetFunction, registers: int) -> list[str]:
    return ["```"] + code_generator_tables(func, registers) + ["```", ""]


def _peephole_section(before, after) -> list[str]:
    lines = ["The rules, grouped under the lecture's characteristics of peephole optimization",
             "(each change is reported under that name):", ""]
    lines += [f"- **{name}**: {example}" for name, example in CHARACTERISTICS]
    lines += ["",
              "Unreachable labelled blocks are those no jump targets after BR/RET",
              "(`unreachable code: removed launch.L5`); an `% eject` or `% skip` comment of a",
              "removed block moves to the branch that now jumps for it. `INC`/`DEC` cost 1",
              "instead of 2 for `ADD Ri, Ri, #1` and keep its `%` comment. Changes on the",
              "sample program:", "", "```"]
    for func in after.all_functions():
        lines += [f"{func.name}: {change}" for change in func.peephole_changes]
    return lines + ["```", "", f"Total cost of the sample: {before.cost()} before, "
                    f"{after.cost()} after peephole optimization.", ""]


def render_codegen_chapter() -> str:
    sample = (ROOT / "examples" / "sample.voy").read_text(encoding="utf-8")
    sample_tac = optimize_program(compile_to_tac(sample)).optimized
    before = generate_target(sample_tac, 4)
    after = optimize_target(before)
    demo_tac = compile_to_tac(REGISTER_DEMO)
    with_two = generate_target(demo_tac, 2)
    with_four = generate_target(demo_tac, 4)
    su_demo = generate_target(compile_to_tac(SETHI_ULLMAN_DEMO), 4)
    lines = ["# 7. Target code generation (PDF Phase 7)", "",
             "*Generated by `python voy.py --report`; do not edit by hand.*", "",
             "## 7.1 The code generator (Lecture 15)", ""] + code_generator_section()
    lines += [
        "## 7.2 The target machine", "",
        "The lecture's machine is byte-addressable (a word is 4 bytes), with registers",
        "R0..Rn-1 and two-address instructions `op source, destination` (`MOV`, `ADD`,",
        "`SUB`, ...). Voyage's VM has registers R0..R(n-1) (`--regs N`, default 4), plus SP",
        "(the argument stack) and FP (the current activation record; one slot holds one",
        "value), and the instructions below. `python voy.py prog.voy --asm` prints the code.",
        "", "| Opcode | Meaning |", "|---|---|",
    ]
    lines += [f"| {op} | {meaning} |" for op, meaning in OPCODES.items()]
    lines += [""] + COMMENTS
    lines += ["## 7.3 Addressing modes", ""] + addressing_section(after)
    lines += ["## 7.4 Instruction cost", ""] + cost_section(after)
    lines += ["## 7.5 Instruction selection", "",
              "Each TAC instruction has a template (`voyage/backend/select.py`):", "",
              "| TAC | Target code |", "|---|---|"]
    lines += [f"| `{tac}` | {code} |" for tac, code in TEMPLATES]
    lines += ["", "`--asm` prints, for every function, the templates it actually used (the",
              "first statement of each kind; registers written R, R', variables by role:",
              "x the result, y and z the operands, v another value stored on the way). The",
              "sample's `launch`:", "", "```", "instruction selection:"]
    lines += format_selection(_function(before, "launch").selection) + ["```", ""]
    lines += ["## 7.6 Register allocation and assignment of temporaries", ""] + REGISTERS_TEXT
    lines += _code_block(_function(with_four, "launch"))
    lines += _tables_block(_function(with_four, "launch"), 4)
    lines += ["The same block with two registers (`--regs 2`): getReg has to spill, and the",
              "table shows where each spilled temporary was stored:", ""]
    lines += _code_block(_function(with_two, "launch"))
    lines += _tables_block(_function(with_two, "launch"), 2)
    lines += ["## 7.7 Instruction ordering: DAG-based code generation (Sethi-Ullman)", ""]
    lines += SETHI_ULLMAN_TEXT + _code_block(_function(su_demo, "launch"))
    lines += ["The right subtree (label 3) is evaluated before the left one (label 2).", "",
              "## 7.8 The lecture's examples compiled by Voyage", ""]
    lines += lecture_examples_section()
    lines += ["## 7.9 Peephole optimization (machine-dependent)", ""]
    lines += _peephole_section(before, after)
    lines += ["## 7.10 Example: the sample's `fact` after peephole optimization", ""]
    lines += _code_block(_function(after, "fact"))
    lines += ["## 7.11 The virtual machine", ""] + VM_TEXT
    return "\n".join(lines)


def write_codegen_report(report_dir: Path) -> list[Path]:
    path = report_dir / "07_codegen.md"
    path.write_text(render_codegen_chapter(), encoding="utf-8", newline="\n")
    return [path]
