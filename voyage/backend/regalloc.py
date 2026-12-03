"""Register allocation inside basic blocks: register and address descriptors, getReg,
spilling, and storing live variables at block ends and calls.

PDF phase: Phase 7 (register allocation, assigning registers to temporary variables).
Concept: the register descriptor and address descriptor of the simple code generator,
and the function getReg (Dragon Book 8.6.1-8.6.3).

The register descriptor says which variables each register currently holds; the address
descriptor says where each variable's current value is: in memory ("mem", its home) and/or
in registers. getReg picks a register for an operand: one already holding it; else an
empty register; else one whose variables are all safe (also in memory, or dead); else it
spills: stores the variables that live only in that register and takes it. Every value
computed into a register is "dirty" (memory is out of date) until stored. At the end of
a block, before a jump, and before a call, dirty variables that may still be needed are
stored, because the next block (or the callee) only looks in memory.
"""

from typing import Callable

from voyage.backend.isa import Opnd, reg
from voyage.ir.tac import Operand

MEMORY = "mem"


class RegisterAllocator:
    def __init__(self, count: int, home: Callable[[Operand], Opnd],
                 emit: Callable[[str, list[Opnd], str], None]) -> None:
        self.count = count
        self.home = home
        self.emit = emit
        self.registers: list[set[Operand]] = [set() for _ in range(count)]   # register descriptors
        self.places: dict[Operand, set] = {}                                  # address descriptors

    # --- descriptors -------------------------------------------------------------------

    def start_block(self) -> None:
        """At a block entry every value is in memory and no register holds anything."""
        self.registers = [set() for _ in range(self.count)]
        self.places = {}

    def locations(self, variable: Operand) -> set:
        return self.places.get(variable, {MEMORY})

    def register_of(self, variable: Operand) -> int | None:
        found = [p for p in self.locations(variable) if p != MEMORY]
        return min(found) if found else None

    def _detach(self, number: int) -> None:
        for variable in self.registers[number]:
            self.places[variable] = self.locations(variable) - {number}
        self.registers[number] = set()

    def _safe(self, variable: Operand, number: int, needed: set[Operand]) -> bool:
        """Can register `number` stop holding `variable` without losing anything?"""
        others = self.locations(variable) - {number}
        return bool(others) or variable not in needed

    # --- getReg --------------------------------------------------------------------------

    def choose(self, avoid: set[int], needed: set[Operand]) -> int:
        """getReg: a register to overwrite, freed and (if necessary) spilled first."""
        candidates = [n for n in range(self.count) if n not in avoid]
        for number in candidates:
            if not self.registers[number]:
                return number
        for number in candidates:
            if all(self._safe(v, number, needed) for v in self.registers[number]):
                self._detach(number)
                return number

        def stores_needed(number: int) -> int:
            return sum(1 for v in self.registers[number] if not self._safe(v, number, needed))

        victim = min(candidates, key=lambda number: (stores_needed(number), number))
        for variable in sorted(self.registers[victim], key=lambda v: v.text):
            if not self._safe(variable, victim, needed):
                self.store(variable, victim, spill=True)
        self._detach(victim)
        return victim

    def store(self, variable: Operand, number: int, spill: bool = False) -> None:
        comment = f"store {variable.text}" + (" (spill)" if spill else "")
        self.emit("ST", [self.home(variable), reg(number)], comment)
        self.places[variable] = self.locations(variable) | {MEMORY}

    def load(self, variable: Operand, avoid: set[int], needed: set[Operand]) -> int:
        """A register holding `variable`, loading it from memory if necessary. A register
        that already holds it is always used, even one in `avoid`: its memory copy may be
        out of date, and two operands sharing a register hold the same value anyway."""
        number = self.register_of(variable)
        if number is not None:
            return number
        number = self.choose(avoid, needed)
        self.emit("LD", [reg(number), self.home(variable)], f"load {variable.text}")
        self.registers[number].add(variable)
        self.places[variable] = self.locations(variable) | {number}
        return number

    def result_register(self, target: Operand, operand_registers: list[int],
                        needed: set[Operand]) -> int:
        """Where `target = ...` is computed: an operand's register if everything in it is
        safe to lose (typically a temporary used for the last time), else getReg."""
        for number in operand_registers:
            if all(v == target or self._safe(v, number, needed) for v in self.registers[number]):
                self._detach(number)
                return number
        return self.choose(set(), needed)

    # --- after an instruction ---------------------------------------------------------

    def assign(self, target: Operand, number: int) -> None:
        """`target` was just computed into register `number`: only that register holds
        it now, and memory is out of date (dirty)."""
        for other in range(self.count):
            self.registers[other].discard(target)
        self._detach(number)
        self.registers[number] = {target}
        self.places[target] = {number}

    def share(self, target: Operand, number: int) -> None:
        """`target = y` where y is in `number`: target now lives in the same register."""
        for other in range(self.count):
            self.registers[other].discard(target)
        self.registers[number].add(target)
        self.places[target] = {number}

    def flush(self, keep: set[Operand]) -> None:
        """Store every dirty variable in `keep` (in a fixed order)."""
        # A variable with no location at all was dead and its register reused: skip it.
        dirty = [v for v, where in self.places.items()
                 if MEMORY not in where and where and v in keep]
        for variable in sorted(dirty, key=lambda v: (v.kind, v.text)):
            self.store(variable, self.register_of(variable))
