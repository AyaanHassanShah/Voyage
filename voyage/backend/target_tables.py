"""The instruction-selection table and the register-assignment table of `--asm`, built
from what the code generator actually did.

PDF phase: Phase 7 (instruction selection; register allocation and assignment of
registers to temporary variables).
Concept: presentation of the simple code generator's decisions (Dragon Book 8.6;
Lecture 15: instruction selection, register allocation and assignment).

Selection: for every kind of TAC statement in a function (`x = y + z`, `x = y + c`,
`if y < z goto L`, ...) the instructions its first occurrence became, with registers
written R, R', R'' and variables by their role (x the result, y and z the operands, v
another value stored on the way). Assignment: for every temporary, the register(s) it
was computed into or used from, its live range in instruction numbers (labels are not
counted, as in the `--asm` listing) and, if getReg had to spill it, where it was stored.
"""

from dataclasses import dataclass, replace

from voyage.backend.isa import Instr, Opnd
from voyage.ir.tac import Operand, Quad
from voyage.semantic.symbol_view import pipe_table

NO_CODE = {"label", "begin", "end"}
PRIMES = ["", "'", "''", "'''"]


@dataclass
class TemporaryRow:
    name: str
    registers: str        # "R1", or "R1, R0" when it was reloaded into another register
    live_range: str       # "3–5" (instruction numbers)
    spilled: str          # "no", or "yes: ST 4(FP) (instruction 6)"


def _abstract(operand: Operand | None, letter: str) -> Operand | None:
    if operand is None or operand.kind in ("func", "type"):
        return operand
    if operand.kind == "const":
        return Operand("const", "c", operand.value)
    if operand.kind == "label":
        return Operand("label", "L")
    return Operand(operand.kind, letter)


def statement_kind(quad: Quad) -> str:
    """`x = y + z`: the statement with its operands named by role."""
    shown = replace(quad, result=_abstract(quad.result, "x"), arg1=_abstract(quad.arg1, "y"),
                    arg2=_abstract(quad.arg2, "z"))
    return shown.text()


def _roles(quad: Quad) -> dict[str, str]:
    roles = {}
    for operand, letter in ((quad.result, "x"), (quad.arg1, "y"), (quad.arg2, "z")):
        if operand is not None and operand.is_variable:
            roles.setdefault(operand.text, letter)
    return roles


def _operand_pattern(instr: Instr, operand: Opnd, roles: dict[str, str],
                     registers: dict[int, str]) -> str:
    def register(number: int) -> str:
        if number not in registers:
            registers[number] = "R" + PRIMES[min(len(registers), len(PRIMES) - 1)]
        return registers[number]
    if operand.mode == "reg":
        return register(operand.number)
    if operand.mode == "imm":
        return "#c"
    if operand.mode in ("mem", "frame"):
        return roles.get(operand.name, "v")
    if operand.mode == "indexed":
        return f"{roles.get(operand.name, 'v')}({register(operand.number)})"
    if operand.mode == "label":
        return "f" if instr.op == "CALL" else "L"
    return operand.text


def instruction_pattern(code: list[Instr], roles: dict[str, str]) -> str:
    registers: dict[int, str] = {}
    shown = []
    for instr in code:
        if instr.is_label:
            continue
        parts = [_operand_pattern(instr, o, roles, registers) for o in instr.operands]
        shown.append(f"{instr.op} {', '.join(parts)}".rstrip())
    return " / ".join(shown) or "(no instruction)"


def selection_rows(emitted: list[tuple[Quad, int, int]], code: list[Instr]) -> list[list[str]]:
    """[statement kind, instructions] for the first statement of every kind."""
    rows: list[list[str]] = []
    seen: set[str] = set()
    for quad, start, end in emitted:
        if quad.op in NO_CODE or (quad.op == "alloc" and start == end):
            continue
        kind = statement_kind(quad)
        if kind not in seen:
            seen.add(kind)
            rows.append([kind, instruction_pattern(code[start:end], _roles(quad))])
    return rows


def _numbers(code: list[Instr]) -> list[int]:
    """numbers[k] = how many instructions (not labels) code[:k] holds."""
    numbers = [0]
    for instr in code:
        numbers.append(numbers[-1] + (0 if instr.is_label else 1))
    return numbers


def _spill(code: list[Instr], numbers: list[int], temp: Operand) -> str:
    for index, instr in enumerate(code):
        if instr.op == "ST" and instr.comment == f"store {temp.text} (spill)":
            return f"yes: ST {instr.operands[0].text} (instruction {numbers[index + 1]})"
    return "no"


def temporary_rows(events: list[tuple[Operand, str, int, int | None]],
                   code: list[Instr]) -> list[TemporaryRow]:
    numbers = _numbers(code)
    order: list[Operand] = []
    found: dict[Operand, list[tuple[str, int, int | None]]] = {}
    for temp, role, end, register in events:
        if temp not in found:
            order.append(temp)
            found[temp] = []
        found[temp].append((role, end, register))
    rows = []
    for temp in order:
        registers: list[str] = []
        for _, _, register in found[temp]:
            if register is not None and f"R{register}" not in registers:
                registers.append(f"R{register}")
        ends = [max(1, numbers[end]) for _, end, _ in found[temp]]
        first, last = min(ends), max(ends)
        span = f"{first}" if first == last else f"{first}–{last}"
        rows.append(TemporaryRow(temp.text, ", ".join(registers) or "—", span,
                                 _spill(code, numbers, temp)))
    return rows


def format_selection(rows: list[list[str]]) -> list[str]:
    return pipe_table(["TAC statement", "Instructions chosen"], rows)


def format_temporaries(rows: list[TemporaryRow], registers: int) -> list[str]:
    if not rows:
        return [f"(no temporaries; {registers} registers)"]
    table = [[r.name, r.registers, r.live_range, r.spilled] for r in rows]
    return [f"{registers} registers (--regs)"] + pipe_table(
        ["Temporary", "Register", "Live range (instructions)", "Spilled?"], table)
