"""Instruction cost with Lecture 15's formula: 1 + the added cost of every operand.

PDF phase: Phase 7 (instruction cost calculation).
Concept: the cost of an instruction is its length in words (Dragon Book 8.2.2; Lecture 15):
fetching the instruction and its extra words costs more than executing it, so the cost
is 1 for the instruction plus the added cost of each operand's addressing mode.

Lecture modes and added costs: absolute `M` 1, register `R` 0, indexed `c(R)` 1,
indirect register `*R` 0, indirect indexed `*c(R)` 1, literal `#c` 1. Voyage's operands
map onto them: a global `limit` and a label or function name are absolute, a frame slot
`2(FP)` and an array element `a(R1)` are indexed, `#5` is a literal, `R1` a register,
and the type tag of `IN`/`ARRAY` is part of the opcode (0). `instruction_cost` accepts a
Voyage instruction or an instruction written in the lecture's syntax (`MOV 4(R0),M`).
"""

import re

from voyage.backend.isa import Instr, Opnd

# Lecture 15's addressing modes: name, form, address, added cost.
MODES = [
    ("Absolute", "M", "M", 1),
    ("Register", "R", "R", 0),
    ("Indexed", "c(R)", "c + contents(R)", 1),
    ("Indirect register", "*R", "contents(R)", 0),
    ("Indirect indexed", "*c(R)", "contents(c + contents(R))", 1),
    ("Literal", "#c", "N/A", 1),
]
ADDED = {form: added for _, form, _, added in MODES}

# Voyage operand mode -> the lecture form it is ("" for the type tag, which costs 0).
VOYAGE_FORM = {"reg": "R", "imm": "#c", "mem": "M", "label": "M", "frame": "c(R)",
               "indexed": "c(R)", "type": ""}

REGISTER = re.compile(r"^R\d+$")
INDEXED = re.compile(r"^-?\w*\(R\d+\)$")


def lecture_form(text: str) -> str:
    """The addressing mode of an operand written in the lecture's syntax."""
    text = text.strip()
    if text.startswith("#"):
        return "#c"
    if text.startswith("*"):
        return "*c(R)" if INDEXED.match(text[1:]) else "*R"
    if REGISTER.match(text):
        return "R"
    if INDEXED.match(text):
        return "c(R)"
    return "M"


def operand_forms(instr: Instr | str) -> list[str]:
    """The lecture form of every operand, in order."""
    if isinstance(instr, str):
        _, _, operands = instr.strip().partition(" ")
        return [lecture_form(part) for part in operands.split(",") if part.strip()]
    if instr.is_label:
        return []
    return [VOYAGE_FORM[operand.mode] for operand in instr.operands]


def instruction_cost(instr: Instr | str) -> int:
    """1 + the added cost of each operand (a label line is not an instruction: 0)."""
    if isinstance(instr, Instr) and instr.is_label:
        return 0
    return 1 + sum(ADDED.get(form, 0) for form in operand_forms(instr))


def cost_terms(instr: Instr | str) -> list[str]:
    """The operands that add cost, by form: ["c(R)", "#c"] for `ST 2(FP), ...`."""
    return [form for form in operand_forms(instr) if ADDED.get(form, 0) > 0]


def cost_text(instr: Instr | str) -> str:
    """`2 (1 + M)`, `3 (1 + c(R) + #c)`, `1 (1)`: the cost and how it is made up."""
    return f"{instruction_cost(instr)} ({' + '.join(['1'] + cost_terms(instr))})"


def total_cost(code: list[Instr]) -> int:
    return sum(instruction_cost(instr) for instr in code)


def operand_form(operand: Opnd) -> str:
    return VOYAGE_FORM[operand.mode]
