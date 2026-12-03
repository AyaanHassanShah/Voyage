"""Instruction selection: one template of target instructions per TAC instruction.

PDF phase: Phase 7 (instruction selection; register allocation is called from here).
Concept: the simple code generator (Dragon Book 8.6): for each three-address instruction
`x = y op z`, get registers for y and z (loading them if needed), get a register for x,
and emit `OP Rx, Ry, Rz`; templates by pattern (8.9, tree-translation templates).

Each TAC opcode has a template below (`_arithmetic`, `_copy`, `_jump_if`, ...). A
constant right operand is used as an immediate (`ADD R1, R1, #4`); a constant left
operand is first moved into a register. At the start of each basic block all registers
are empty; before a jump and at the end of the block the dirty variables still needed
are stored; before a call every dirty variable still needed is stored and afterwards no
register is trusted, because the callee uses the registers freely and may change globals.
The result of a call arrives in R0. Labels are made unique per function (`fact.L1`).
"""

from voyage.backend.isa import (
    ARITHMETIC, BRANCH, CONVERT, SET_ON, Instr, Opnd, frame, imm, indexed, label_ref, mem, reg,
    type_ref,
)
from voyage.backend.regalloc import RegisterAllocator
from voyage.ir.tac import Operand, Quad
from voyage.opt.cfg import build_cfg
from voyage.opt.dataflow import live_variables, step_live
from voyage.opt.defuse import defined_variable, global_operands, used_variables


def frame_layout(params: list[Operand], quads: list[Quad]) -> dict[Operand, int]:
    """Slots of the activation record: the parameters first, then every local and
    temporary the code mentions, in order of first appearance. (The layout does not
    depend on `alloc` instructions, which the optimizer may remove.)"""
    slots: dict[Operand, int] = {}
    for param in params:
        slots[param] = len(slots)
    for quad in quads:
        for operand in (quad.arg1, quad.arg2, quad.result):
            if operand is not None and operand.kind in ("local", "temp") and operand not in slots:
                slots[operand] = len(slots)
    return slots



def _temporaries(operands: list[Operand]) -> list[Operand]:
    """The distinct temporaries among the operands, in order."""
    found: list[Operand] = []
    for operand in operands:
        if operand.kind == "temp" and operand not in found:
            found.append(operand)
    return found


def _loaded_into(code: list[Instr], variable: Operand) -> int | None:
    """The register an `LD R, ...  % load x` of this stretch of code loaded x into."""
    for instr in code:
        if instr.op == "LD" and instr.comment == f"load {variable.text}":
            return instr.operands[0].number
    return None

class InstructionSelector:
    def __init__(self, name: str, params: list[Operand], quads: list[Quad],
                 registers: int) -> None:
        self.name = name
        self.quads = quads
        self.layout = frame_layout(params, quads)
        self.globals = global_operands(quads)
        self.code: list[Instr] = []
        self.current: Quad | None = None
        # A statement's `%` text waits here until the first instruction emitted for that
        # same statement (pending_stmt); a label's text goes on the label line itself.
        self.pending_source = ""
        self.pending_stmt = 0
        self.label_source = ""
        self.next_stmt = {id(quad): (quads[i + 1].stmt if i + 1 < len(quads) else -1)
                          for i, quad in enumerate(quads)}
        returns = [quad for quad in quads if quad.op == "return"]
        self.epilogue = returns[-1] if returns else None   # the function's last return
        self.needed: set[Operand] = set()
        self.block_live_out: set[Operand] = set()
        self.allocator = RegisterAllocator(registers, self.home, self._emit_from_allocator)
        # What happened, for the --asm tables: the instructions each TAC statement became
        # (quad, first, end index in code), and every definition or use of a temporary
        # (temporary, "def" or "use", index after its instructions, register or None).
        self.emitted: list[tuple[Quad, int, int]] = []
        self.temp_events: list[tuple[Operand, str, int, int | None]] = []

    # --- output ----------------------------------------------------------------------------

    def home(self, variable: Operand) -> Opnd:
        if variable.kind == "global":
            return mem(variable.text)
        return frame(self.layout[variable], variable.text)

    def _emit_raw(self, op: str, operands: list[Opnd], comment: str = "",
                  write_back: bool = False) -> None:
        line, col = (self.current.line, self.current.col) if self.current else (0, 0)
        stmt = self.current.stmt if self.current else 0
        source = ""
        if op == "LABEL" and self.label_source:
            source = self.label_source
            self.label_source = ""
        elif (self.pending_source and op != "LABEL" and not write_back
                and stmt == self.pending_stmt):
            # The first instruction that computes something for the statement.
            source = self.pending_source
            self.pending_source = ""
        outer = self.current.outer if self.current else 0
        self.code.append(Instr(op, operands, line, col, comment, source, stmt, outer))

    def _emit_from_allocator(self, op: str, operands: list[Opnd], comment: str = "") -> None:
        """The register allocator's loads belong to the current statement; its stores
        write back values of earlier statements, so they never take a statement's text."""
        self._emit_raw(op, operands, comment, write_back=op == "ST")

    def emit(self, op: str, *operands: Opnd, comment: str = "") -> None:
        self._emit_raw(op, list(operands), comment)

    def label(self, tac_label: Operand) -> Opnd:
        return label_ref(f"{self.name}.{tac_label.text}")

    # --- driving the blocks ------------------------------------------------------------

    def generate(self) -> list[Instr]:
        cfg = build_cfg(self.quads)
        solution = live_variables(cfg, self.globals)
        for block in cfg.blocks:
            self.allocator.start_block()
            self.block_live_out = solution.out[block.index] | self.globals
            live_after = self._live_after(block.quads, solution.out[block.index])
            ended = False
            for quad, after in zip(block.quads, live_after):
                self.current = quad
                if quad.source:
                    self._take_mark(quad)
                self.needed = after | self.globals
                used = _temporaries(used_variables(quad))
                held = {t: self.allocator.register_of(t) for t in used}
                start = len(self.code)
                ended = self.translate(quad) or ended
                self.emitted.append((quad, start, len(self.code)))
                self._record_temporaries(quad, held, start)
            if not ended:
                self.allocator.flush(self.block_live_out)
        return self.code

    def _record_temporaries(self, quad: Quad, held: dict[Operand, int | None],
                            start: int) -> None:
        """A use is in the register that held the temporary before the instruction, or
        the one it was loaded into (after a spill); a definition in the register it was
        computed into."""
        end = len(self.code)
        for temp, register in held.items():
            if register is None:
                register = _loaded_into(self.code[start:end], temp)
            self.temp_events.append((temp, "use", end, register))
        result = defined_variable(quad)
        if result is not None and result.kind == "temp":
            self.temp_events.append((result, "def", end, self.allocator.register_of(result)))

    def _take_mark(self, quad: Quad) -> None:
        """A marked label whose statement continues with the next instruction (the test
        of a while loop) passes its text on; one followed by another statement (the body
        of a do-while: `do`) keeps it on the label line."""
        if quad.op == "label" and self.next_stmt[id(quad)] != quad.stmt:
            self.label_source = quad.source
        else:
            self.pending_source = quad.source
            self.pending_stmt = quad.stmt

    def _live_after(self, quads: list[Quad], live_out: set[Operand]) -> list[set[Operand]]:
        after: list[set[Operand]] = [set() for _ in quads]
        live = set(live_out)
        for index in range(len(quads) - 1, -1, -1):
            after[index] = live
            live = step_live(live, quads[index], self.globals)
        return after

    # --- operand helpers ---------------------------------------------------------------

    def _need(self, *operands: Operand | None) -> set[Operand]:
        return self.needed | {o for o in operands if o is not None and o.is_variable}

    def _register(self, operand: Operand, avoid: set[int], needed: set[Operand]) -> int:
        """A register holding the operand's value (constants are moved in)."""
        if operand.kind == "const":
            number = self.allocator.choose(avoid, needed)
            self.emit("MOV", reg(number), imm(operand.value, operand.text))
            return number
        return self.allocator.load(operand, avoid, needed)

    def _source(self, operand: Operand, avoid: set[int], needed: set[Operand]) -> Opnd:
        """A right operand: an immediate for a constant, else a register."""
        if operand.kind == "const":
            return imm(operand.value, operand.text)
        return reg(self._register(operand, avoid, needed))

    # --- templates ---------------------------------------------------------------------

    def translate(self, quad: Quad) -> bool:
        """Emit code for one TAC instruction. Returns True if it ended the block (a
        jump or return), after which no end-of-block stores are needed."""
        op = quad.op
        if op in ARITHMETIC or op in SET_ON:
            self._binary(quad, ARITHMETIC.get(op) or SET_ON[op])
        elif op in ("neg", "not") or op in CONVERT:
            self._unary(quad, {"neg": "NEG", "not": "NOT"}.get(op) or CONVERT[op])
        elif op == "copy":
            self._copy(quad)
        elif op == "load":
            self._load(quad)
        elif op == "store":
            self._store(quad)
        elif op == "boundscheck":
            needed = self._need(quad.arg2)
            self.emit("CHK", self.home(quad.arg1), self._source(quad.arg2, set(), needed))
        elif op == "size":
            number = self.allocator.choose(set(), self.needed)
            self.emit("LEN", reg(number), self.home(quad.arg1))
            self.allocator.assign(quad.result, number)
        elif op == "read":
            number = self.allocator.choose(set(), self.needed)
            self.emit("IN", reg(number), type_ref(quad.arg1.value[0], None))
            self.allocator.assign(quad.result, number)
        elif op == "print":
            self.emit("OUT", self._source(quad.arg1, set(), self._need(quad.arg1)))
        elif op == "println":
            self.emit("OUTLN")
        elif op == "param":
            self._param(quad)
        elif op == "call":
            self._call(quad)
        elif op == "return":
            self._return(quad)
            return True
        elif op == "goto":
            self.allocator.flush(self.block_live_out)
            self.emit("BR", self.label(quad.result))
            return True
        elif op.startswith("if"):
            self._jump_if(quad)
            return True
        elif op == "label":
            self.emit("LABEL", self.label(quad.result))
        elif op == "alloc":
            if quad.arg1.value[1] is not None:   # arrays get storage; scalars need no code
                name, size = quad.arg1.value
                self.emit("ARRAY", self.home(quad.result), type_ref(name, size))
        elif op == "begin":
            self.emit("LABEL", label_ref(self.name))
        elif op != "end":
            raise ValueError(f"no target template for TAC op {op!r}")
        return False

    def _binary(self, quad: Quad, opcode: str) -> None:
        needed = self._need(quad.arg1, quad.arg2)
        avoid = set()
        if quad.arg2 is not None and quad.arg2.is_variable:
            held = self.allocator.register_of(quad.arg2)
            if held is not None:
                avoid.add(held)                  # keep z's register while loading y
        left = self._register(quad.arg1, avoid, needed)
        if quad.arg2 == quad.arg1 and quad.arg1.is_variable:
            right = reg(left)                    # n * n: both operands in one register
        else:
            right = self._source(quad.arg2, {left}, needed)
        operand_registers = [left] + ([right.number] if right.mode == "reg" else [])
        target = self.allocator.result_register(quad.result, operand_registers, self.needed)
        self.emit(opcode, reg(target), reg(left), right)
        self.allocator.assign(quad.result, target)

    def _unary(self, quad: Quad, opcode: str) -> None:
        source = self._register(quad.arg1, set(), self._need(quad.arg1))
        target = self.allocator.result_register(quad.result, [source], self.needed)
        self.emit(opcode, reg(target), reg(source))
        self.allocator.assign(quad.result, target)

    def _copy(self, quad: Quad) -> None:
        if quad.arg1 == quad.result:
            return
        if quad.arg1.kind == "const":
            number = self.allocator.choose(set(), self.needed)
            self.emit("MOV", reg(number), imm(quad.arg1.value, quad.arg1.text))
            self.allocator.assign(quad.result, number)
            return
        number = self.allocator.load(quad.arg1, set(), self._need(quad.arg1))
        self.allocator.share(quad.result, number)

    def _load(self, quad: Quad) -> None:
        offset = self._register(quad.arg2, set(), self._need(quad.arg2))
        target = self.allocator.result_register(quad.result, [offset], self.needed)
        self.emit("LD", reg(target), indexed(self.home(quad.arg1), offset),
                  comment=f"load {quad.arg1.text}")
        self.allocator.assign(quad.result, target)

    def _store(self, quad: Quad) -> None:
        needed = self._need(quad.arg1, quad.arg2)
        offset = self._register(quad.arg1, set(), needed)
        value = self._register(quad.arg2, {offset}, needed)
        self.emit("ST", indexed(self.home(quad.result), offset), reg(value),
                  comment=f"store {quad.result.text}")

    def _param(self, quad: Quad) -> None:
        operand = quad.arg1
        if operand.kind == "const":
            self.emit("PUSH", imm(operand.value, operand.text))
            return
        held = self.allocator.register_of(operand)
        # Arrays are never in registers: their reference is pushed from memory.
        self.emit("PUSH", reg(held) if held is not None else self.home(operand))

    def _call(self, quad: Quad) -> None:
        self.allocator.flush(self.needed - ({quad.result} if quad.result else set()))
        self.emit("CALL", label_ref(quad.arg1.text), imm(quad.arg2.value, quad.arg2.text),
                  comment=f"call {quad.arg1.text}")
        self.allocator.start_block()             # the callee used every register
        if quad.result is not None:
            self.allocator.assign(quad.result, 0)

    def _return(self, quad: Quad) -> None:
        # Store dirty globals before R0 is overwritten: a global may live in R0.
        value = quad.arg1
        number = None
        if value is not None and value.kind != "const":
            number = self.allocator.load(value, set(), self._need(value))
        self.allocator.flush(self.globals)
        if value is not None and value.kind == "const":
            self.emit("MOV", reg(0), imm(value.value, value.text))
        elif number is not None and number != 0:
            self.emit("MOV", reg(0), reg(number))
        elif value is None and self.name == "launch":
            self.emit("MOV", reg(0), imm(0, "0"))     # no exit code given: exit code 0
        # The function's last return is its epilogue: the VM's RET pops the activation
        # record (the lecture's `leave`, "restore SP, BP") and returns.
        self.emit("RET", comment="restore SP, BP" if quad is self.epilogue else "return")

    def _jump_if(self, quad: Quad) -> None:
        needed = self._need(quad.arg1, quad.arg2)
        if quad.op in ("iftrue", "iffalse"):
            left = self._register(quad.arg1, set(), needed)
            right = imm(True, "on")
            branch = "BEQ" if quad.op == "iftrue" else "BNE"
        else:
            avoid = set()
            if quad.arg2.is_variable and self.allocator.register_of(quad.arg2) is not None:
                avoid.add(self.allocator.register_of(quad.arg2))
            left = self._register(quad.arg1, avoid, needed)
            right = self._source(quad.arg2, {left}, needed)
            branch = BRANCH[quad.op[2:]]
        self.allocator.flush(self.block_live_out)   # stores do not change registers
        self.emit("CMP", reg(left), right)
        self.emit(branch, self.label(quad.result))
