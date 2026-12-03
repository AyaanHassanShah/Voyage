"""The Voyage virtual machine: executes the target code (`--run`, and the default action).

PDF phase: Phase 7 (executable or simulated target).
Concept: a simulated register machine with a control stack of activation records
(Dragon Book 7.2 for the run-time stack, 8.2 for the target machine).

The VM has the general registers, a value stack for arguments, a globals area, and a
stack of activation records (frames); FP is the frame on top. CALL f, n creates f's
frame, moves the n pushed arguments into its first slots and remembers the return
address; RET pops the frame and continues after the CALL. Values are Python values as in
the TAC interpreter, and the same run-time semantics (voyage/ops.py), input rules and
output spacing are used, so both executors print exactly the same. Run-time errors carry
the source line and column stored in the failing instruction.
"""

from dataclasses import dataclass, field
from typing import TextIO

from voyage import ops
from voyage.backend.isa import ARITHMETIC, BRANCH, CONVERT, SET_ON, Instr, Opnd
from voyage.diagnostics import exit_code_for_land_value
from voyage.ir.tac import WIDTHS
from voyage.ir.tac_interp import CALL_DEPTH_LIMIT, ArrayValue, InputReader, Output, source_name

OPERATOR_OF = {opcode: op for op, opcode in ARITHMETIC.items()}
RELATION_OF_SET = {opcode: op for op, opcode in SET_ON.items()}
RELATION_OF_BRANCH = {opcode: op for op, opcode in BRANCH.items()}
CAST_OF = {opcode: name for name, opcode in CONVERT.items()}


@dataclass
class ActivationRecord:
    function: str
    slots: list = field(default_factory=list)
    return_address: int = -1


@dataclass
class TargetImage:
    """Everything the VM needs: the code of the whole program and frame sizes."""

    code: list[Instr]
    frame_sizes: dict[str, int]


class StepLimitExceeded(Exception):
    """Raised when a VM run with a step limit (the browser interface) executes more
    instructions than allowed; `instr` is the instruction it stopped at. The command
    line never sets a limit, so this is not a Voyage run-time error code."""

    def __init__(self, limit: int, instr: Instr) -> None:
        super().__init__(f"stopped after {limit} instructions")
        self.limit = limit
        self.instr = instr


class VirtualMachine:
    def __init__(self, image: TargetImage, registers: int, stdin: TextIO,
                 stdout: TextIO, step_limit: int | None = None) -> None:
        self.step_limit = step_limit
        self.code = image.code
        self.frame_sizes = image.frame_sizes
        self.labels = {instr.operands[0].name: index for index, instr in enumerate(self.code)
                       if instr.is_label}
        self.registers: list = [None] * registers
        self.globals: dict[str, object] = {}
        # The entry code (global initialization) runs in its own frame, for temporaries.
        self.frames = [ActivationRecord("<entry>", [None] * self.frame_sizes.get("<entry>", 0))]
        self.stack: list = []
        self.compared: tuple = (None, None)
        self.input = InputReader(stdin)
        self.output = Output(stdout)

    # --- operands ----------------------------------------------------------------------

    def read(self, operand: Opnd) -> object:
        if operand.mode == "reg":
            return self.registers[operand.number]
        if operand.mode == "imm":
            return operand.value
        if operand.mode == "mem":
            return self.globals[operand.name]
        if operand.mode == "frame":
            return self.frames[-1].slots[operand.value]
        if operand.mode == "indexed":
            array = self.read(operand.value)
            return array.elements[self.registers[operand.number] // array.width]
        raise ValueError(f"cannot read operand {operand.text}")

    def write(self, operand: Opnd, value: object) -> None:
        if operand.mode == "reg":
            self.registers[operand.number] = value
        elif operand.mode == "mem":
            self.globals[operand.name] = value
        elif operand.mode == "frame":
            self.frames[-1].slots[operand.value] = value
        elif operand.mode == "indexed":
            array = self.read(operand.value)
            array.elements[self.registers[operand.number] // array.width] = value
        else:
            raise ValueError(f"cannot write operand {operand.text}")

    # --- execution -----------------------------------------------------------------------

    def run(self) -> int:
        """Run from the first instruction to HALT; return the exit code. Raises
        ops.VoyageRuntimeError (with .line and .col) on a run-time error."""
        pc = 0
        executed = 0
        while True:
            instr = self.code[pc]
            pc += 1
            executed += 1
            if self.step_limit is not None and executed > self.step_limit:
                raise StepLimitExceeded(self.step_limit, instr)
            try:
                if instr.op == "HALT":
                    result = self.registers[0]
                    is_int = isinstance(result, int) and not isinstance(result, bool)
                    return exit_code_for_land_value(result if is_int else 0)
                pc = self.step(instr, pc)
            except ops.VoyageRuntimeError as error:
                error.line, error.col = instr.line, instr.col
                raise

    def step(self, instr: Instr, pc: int) -> int:
        """Execute one instruction; return the address of the next one."""
        op, operands = instr.op, instr.operands
        if op in ("LD", "ST", "MOV"):
            self.write(operands[0], self.read(operands[1]))
        elif op in OPERATOR_OF:
            value = ops.binary(OPERATOR_OF[op], self.read(operands[1]), self.read(operands[2]))
            self.write(operands[0], value)
        elif op == "SHL":
            self.write(operands[0], self.read(operands[1]) << self.read(operands[2]))
        elif op in ("INC", "DEC"):
            step = 1 if op == "INC" else -1
            self.write(operands[0], ops.binary("+", self.read(operands[0]), step))
        elif op in RELATION_OF_SET:
            value = ops.binary(RELATION_OF_SET[op], self.read(operands[1]), self.read(operands[2]))
            self.write(operands[0], value)
        elif op == "NEG":
            self.write(operands[0], ops.unary("-", self.read(operands[1])))
        elif op == "NOT":
            self.write(operands[0], ops.unary("not", self.read(operands[1])))
        elif op in CAST_OF:
            self.write(operands[0], ops.cast(CAST_OF[op], self.read(operands[1])))
        elif op == "CMP":
            self.compared = (self.read(operands[0]), self.read(operands[1]))
        elif op in RELATION_OF_BRANCH:
            if ops.binary(RELATION_OF_BRANCH[op], *self.compared):
                return self.labels[instr.target]
        elif op == "BR":
            return self.labels[instr.target]
        elif op == "CALL":
            return self._call(instr, pc)
        elif op == "RET":
            return self.frames.pop().return_address
        elif op == "PUSH":
            self.stack.append(self.read(operands[0]))
        elif op == "POP":
            self.write(operands[0], self.stack.pop())
        else:
            self._data(instr)
        return pc

    def _call(self, instr: Instr, pc: int) -> int:
        if len(self.frames) > CALL_DEPTH_LIMIT:
            raise ops.VoyageRuntimeError("R406", f"call depth limit of {CALL_DEPTH_LIMIT} "
                                                 "exceeded (runaway recursion?)")
        name = instr.target
        count = instr.operands[1].value
        args = self.stack[len(self.stack) - count:]
        del self.stack[len(self.stack) - count:]
        record = ActivationRecord(name, [None] * self.frame_sizes[name], pc)
        record.slots[:count] = args
        self.frames.append(record)
        return self.labels[name]

    def _data(self, instr: Instr) -> None:
        """Input, output, arrays and labels."""
        op, operands = instr.op, instr.operands
        if op == "IN":
            self.write(operands[0], self.input.read(operands[1].value[0]))
        elif op == "OUT":
            self.output.item(self.read(operands[0]))
        elif op == "OUTLN":
            self.output.newline()
        elif op == "CHK":
            array, index = self.read(operands[0]), self.read(operands[1])
            if not 0 <= index < len(array.elements):
                raise ops.VoyageRuntimeError("R401", f"index {index} is out of range for array "
                                                     f"'{array.name}' of size {len(array.elements)}")
        elif op == "LEN":
            self.write(operands[0], len(self.read(operands[1]).elements))
        elif op == "ARRAY":
            name, size = operands[1].value
            elements = [ops.DEFAULT_VALUES[name]] * size
            self.write(operands[0], ArrayValue(source_name(operands[0].name), elements,
                                               WIDTHS[name]))
        elif op != "LABEL":
            raise ValueError(f"the VM does not know {op!r}")


def run_vm(image: TargetImage, registers: int, stdin: TextIO, stdout: TextIO,
           step_limit: int | None = None) -> int:
    return VirtualMachine(image, registers, stdin, stdout, step_limit).run()
