"""The target machine: a register machine with addressing modes.

PDF phase: Phase 7 (target instruction set).
Concept: the target language of the Dragon Book's simple code generator (8.2.1),
designed for Voyage: three-address instructions `OP Rd, Rs, src`.

General registers R0..R(n-1) (`--regs N`, default 4), plus SP and FP. Addressing modes:
register `R1`; immediate `#5`; direct memory `limit` (globals); frame-relative `3(FP)`
(the 4th slot of the current activation record; one slot holds one value); indexed
`a(R1)` (the array whose reference is in `a`, at byte offset R1). Costs follow Lecture
15's formula, in `cost.py`.
"""

from dataclasses import dataclass

ARITHMETIC = {"+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV", "%": "MOD"}
SET_ON = {"<": "SLT", "<=": "SLE", ">": "SGT", ">=": "SGE", "==": "SEQ", "!=": "SNE"}
BRANCH = {"<": "BLT", "<=": "BLE", ">": "BGT", ">=": "BGE", "==": "BEQ", "!=": "BNE"}
CONVERT = {"int": "TOINT", "real": "TOREAL", "chr": "TOCHR", "str": "TOSTR", "bit": "TOBIT"}

# Every opcode with a one-line meaning (used in the report).
OPCODES: dict[str, str] = {
    "LD": "LD Rd, src: load a value from memory (or an immediate) into Rd",
    "ST": "ST dst, Rs: store Rs into memory",
    "MOV": "MOV Rd, src: copy a register or an immediate into Rd",
    "ADD": "ADD Rd, Rs, src: Rd = Rs + src (int, real, or str concatenation)",
    "SUB": "SUB Rd, Rs, src: Rd = Rs - src",
    "MUL": "MUL Rd, Rs, src: Rd = Rs * src",
    "DIV": "DIV Rd, Rs, src: Rd = Rs / src (int division truncates toward zero)",
    "MOD": "MOD Rd, Rs, src: Rd = Rs % src (sign of the dividend)",
    "SHL": "SHL Rd, Rs, #k: Rd = Rs * 2^k (integers; used by the peephole optimizer)",
    "INC": "INC Rd: Rd = Rd + 1 (machine idiom; used by the peephole optimizer)",
    "DEC": "DEC Rd: Rd = Rd - 1 (machine idiom; used by the peephole optimizer)",
    "NEG": "NEG Rd, Rs: Rd = -Rs",
    "NOT": "NOT Rd, Rs: Rd = not Rs (bit)",
    "SLT": "SLT/SLE/SGT/SGE/SEQ/SNE Rd, Rs, src: Rd = (Rs op src) as a bit",
    "CMP": "CMP Rs, src: compare, for the next conditional branch",
    "BLT": "BLT/BLE/BGT/BGE/BEQ/BNE L: branch if the last comparison held",
    "BR": "BR L: branch always",
    "CALL": "CALL f, n: new activation record for f, its first n slots taken from the stack",
    "RET": "RET: return to the caller (the result is in R0)",
    "PUSH": "PUSH src: push an argument",
    "POP": "POP Rd: pop a value (part of the ISA; CALL moves the arguments itself)",
    "IN": "IN Rd, type: read a value of the given type (listen)",
    "OUT": "OUT src: print one item, space-separated (beam)",
    "OUTLN": "OUTLN: end the output line",
    "TOINT": "TOINT/TOREAL/TOCHR/TOSTR/TOBIT Rd, Rs: conversions (casts)",
    "CHK": "CHK a, src: stop with R401 unless 0 <= src < size of a",
    "LEN": "LEN Rd, a: the number of elements of array a",
    "ARRAY": "ARRAY a, type[n]: a new array, every element the type's default",
    "HALT": "HALT: stop; the exit code is in R0",
}

@dataclass(frozen=True)
class Opnd:
    """A target operand."""

    mode: str            # "reg", "imm", "mem", "frame", "indexed", "label", "type"
    text: str            # printed form
    number: int = -1     # register number (reg; the index register of indexed)
    value: object = None  # imm: the value; frame: slot; indexed: base Opnd; type: (name, size)
    name: str = ""       # variable name (mem, frame) or label name


def reg(number: int) -> Opnd:
    return Opnd("reg", f"R{number}", number=number)


def imm(value: object, text: str) -> Opnd:
    return Opnd("imm", "#" + text, value=value)


def mem(name: str) -> Opnd:
    return Opnd("mem", name, name=name)


def frame(slot: int, name: str) -> Opnd:
    return Opnd("frame", f"{slot}(FP)", value=slot, name=name)


def indexed(base: Opnd, register: int) -> Opnd:
    return Opnd("indexed", f"{base.text}(R{register})", number=register, value=base,
                name=base.name)


def label_ref(name: str) -> Opnd:
    return Opnd("label", name, name=name)


def type_ref(name: str, size: int | None) -> Opnd:
    text = name if size is None else f"{name}[{size}]"
    return Opnd("type", text, value=(name, size))


@dataclass
class Instr:
    op: str                     # an opcode, or "LABEL" for a label line
    operands: list[Opnd]
    line: int = 0               # source position, for run-time errors
    col: int = 0
    comment: str = ""           # what the instruction does: "load a", "store x", "call f"
    source: str = ""            # the statement it starts, e.g. "while (x < limit)"
    stmt: int = 0               # the statement it belongs to (Quad.stmt)
    outer: int = 0              # the statement that directly contains it (Quad.outer)

    @property
    def shown_comment(self) -> str:
        """The `%` comment of the listing: the statement if it starts one, else what the
        instruction does. The VM never looks at comments."""
        return self.source or self.comment

    @property
    def is_label(self) -> bool:
        return self.op == "LABEL"

    @property
    def target(self) -> str | None:
        """The label a branch or call jumps to."""
        for operand in self.operands:
            if operand.mode == "label":
                return operand.name
        return None

    def text(self) -> str:
        if self.is_label:
            return f"{self.operands[0].name}:"
        operands = ", ".join(o.text for o in self.operands)
        return f"{self.op} {operands}".rstrip()

