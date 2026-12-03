"""Peephole optimization of the target code (machine-dependent optimization).

PDF phase: Phase 6/7 (machine-dependent optimization).
Concept: peephole optimization over a sliding window of target instructions (Dragon
Book 8.7): redundant loads and stores, unreachable code, flow-of-control optimizations
(jumps to jumps, jumps to the next instruction), algebraic simplification, reduction
in strength and machine idioms (Lectures 13-14).

The rules are applied to a function's instruction list until none applies:
  redundant load/store   ST x, R  followed by  LD R, x   -> the LD is dropped
                         LD R, x  followed by  ST x, R   -> the ST is dropped
  jump to jump           BR L1 where L1: BR L2           -> BR L2 (also conditional branches)
  jump to next           BR L when L is the next label   -> dropped
  unreachable code       after BR, RET or HALT up to the next label -> dropped;
                         a labelled block whose label no jump targets, after BR or RET
                         -> removed (its `% eject`-style comment moves to the jump that
                         now does its job)
  algebraic identities   ADD/SUB Rd, Rs, #0 and MUL/DIV Rd, Rs, #1 -> MOV Rd, Rs;
                         MOV R, R -> dropped
  strength reduction     MUL Rd, Rs, #2 -> ADD Rd, Rs, Rs;  MUL Rd, Rs, #2^k -> SHL Rd, Rs, #k
  machine idiom          ADD Ri, Ri, #1 -> INC Ri;  SUB Ri, Ri, #1 (ADD Ri, Ri, #-1) -> DEC Ri
Each change is reported under the lecture's name for its characteristic ("flow of
control: jump to jump: ...", "machine idiom: ...").
Rules that look at two instructions only apply when no label separates them, because a
label means control can arrive from elsewhere.
"""

from dataclasses import replace

from voyage.backend.isa import BRANCH, Instr, imm, label_ref

BRANCHES = set(BRANCH.values()) | {"BR"}


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _immediate(instr: Instr, position: int) -> object | None:
    operand = instr.operands[position]
    return operand.value if operand.mode == "imm" else None


def _hand_on(instr: Instr, carried: Instr | None) -> tuple[Instr, Instr | None]:
    """A dropped instruction that started a statement (`carried`) hands the statement's
    `%` text to the next instruction of the same statement that does not start one
    itself. Returns the (possibly marked) instruction and what is still carried."""
    if carried is not None and not instr.is_label and not instr.source \
            and instr.stmt == carried.stmt and not _is_write_back(instr):
        return replace(instr, source=carried.source), None
    return instr, carried


def _is_write_back(instr: Instr) -> bool:
    """A store of a variable to its home (only the register allocator emits these; an
    array element store uses the indexed mode). It belongs to an earlier statement."""
    return instr.op == "ST" and instr.operands[0].mode != "indexed"


def _carry(dropped: Instr, carried: Instr | None) -> Instr | None:
    return dropped if dropped.source else carried


def redundant_load_store(code: list[Instr]) -> tuple[list[Instr], list[str]]:
    result: list[Instr] = []
    changes: list[str] = []
    carried: Instr | None = None
    for instr in code:
        previous = result[-1] if result else None
        if previous is not None and not instr.is_label:
            if (previous.op == "ST" and instr.op == "LD"
                    and previous.operands[0] == instr.operands[1]
                    and previous.operands[1] == instr.operands[0]):
                changes.append(f"redundant load/store: dropped {instr.text()} "
                               f"after {previous.text()}")
                carried = _carry(instr, carried)
                continue
            if (previous.op == "LD" and instr.op == "ST"
                    and previous.operands[1] == instr.operands[0]
                    and previous.operands[0] == instr.operands[1]):
                changes.append(f"redundant load/store: dropped {instr.text()} "
                               f"after {previous.text()}")
                carried = _carry(instr, carried)
                continue
        new, carried = _hand_on(instr, carried)
        result.append(new)
    return result, changes


def _label_positions(code: list[Instr]) -> dict[str, int]:
    return {instr.operands[0].name: index for index, instr in enumerate(code) if instr.is_label}


def _first_real(code: list[Instr], start: int) -> Instr | None:
    """The first instruction at or after `start` that is not a label."""
    for instr in code[start:]:
        if not instr.is_label:
            return instr
    return None


def jump_to_jump(code: list[Instr]) -> tuple[list[Instr], list[str]]:
    labels = _label_positions(code)
    result: list[Instr] = []
    changes: list[str] = []
    for instr in code:
        if instr.op in BRANCHES and instr.target in labels:
            destination = _first_real(code, labels[instr.target])
            if (destination is not None and destination.op == "BR"
                    and destination.target != instr.target):
                new = replace(instr, operands=[label_ref(destination.target)])
                changes.append(f"flow of control: jump to jump: {instr.text()} -> {new.text()}")
                instr = new
        result.append(instr)
    return result, changes


def jump_to_next(code: list[Instr]) -> tuple[list[Instr], list[str]]:
    result: list[Instr] = []
    changes: list[str] = []
    carried: Instr | None = None
    for index, instr in enumerate(code):
        if instr.op == "BR":
            following = index + 1
            while following < len(code) and code[following].is_label:
                if code[following].operands[0].name == instr.target:
                    break
                following += 1
            if following < len(code) and code[following].is_label:
                changes.append(f"flow of control: jump to next: dropped {instr.text()}")
                carried = _carry(instr, carried)
                continue
        new, carried = _hand_on(instr, carried)
        result.append(new)
    return result, changes


def unreachable(code: list[Instr]) -> tuple[list[Instr], list[str]]:
    result: list[Instr] = []
    changes: list[str] = []
    dead = False
    for instr in code:
        if instr.is_label:
            dead = False
        elif dead:
            changes.append(f"unreachable code: dropped {instr.text()}")
            continue
        result.append(instr)
        if instr.op in ("BR", "RET", "HALT"):
            dead = True
    return result, changes


def algebraic(code: list[Instr]) -> tuple[list[Instr], list[str]]:
    result: list[Instr] = []
    changes: list[str] = []
    carried: Instr | None = None
    for instr in code:
        instr, carried = _hand_on(instr, carried)
        new: Instr | None = instr
        if instr.op in ("ADD", "SUB", "MUL", "DIV") and len(instr.operands) == 3:
            value = _immediate(instr, 2)
            identity = 0 if instr.op in ("ADD", "SUB") else 1
            if _is_int(value) and value == identity:
                new = replace(instr, op="MOV", operands=instr.operands[:2])
        if new is not None and new.op == "MOV" and new.operands[0] == new.operands[1]:
            new = None
        if new is not instr:
            shown = "dropped" if new is None else f"-> {new.text()}"
            changes.append(f"algebraic simplification: {instr.text()} {shown}")
        if new is None:
            carried = _carry(instr, carried)
        else:
            result.append(new)
    return result, changes


def strength_reduction(code: list[Instr]) -> tuple[list[Instr], list[str]]:
    result: list[Instr] = []
    changes: list[str] = []
    for instr in code:
        value = _immediate(instr, 2) if instr.op == "MUL" else None
        if _is_int(value) and value >= 2 and value & (value - 1) == 0:
            if value == 2:
                source = instr.operands[1]
                new = replace(instr, op="ADD", operands=[instr.operands[0], source, source])
            else:
                shift = value.bit_length() - 1
                new = replace(instr, op="SHL",
                              operands=instr.operands[:2] + [imm(shift, str(shift))])
            changes.append(f"strength reduction: {instr.text()} -> {new.text()}")
            instr = new
        result.append(instr)
    return result, changes


def _removable_block(code: list[Instr], targets: set[str]) -> tuple[int, int] | None:
    """(start, end) of the first labelled block that cannot be reached: its label is the
    target of no jump, and the instruction before it is BR or RET, so control cannot
    fall into it either. The block runs up to the next label."""
    for index, instr in enumerate(code):
        if not instr.is_label or index == 0 or instr.operands[0].name in targets:
            continue
        if code[index - 1].op not in ("BR", "RET"):
            continue
        end = index + 1
        while end < len(code) and not code[end].is_label:
            end += 1
        return index, end
    return None


def _move_comment(removed: Instr, code: list[Instr]) -> list[Instr]:
    """A removed jump that carried a statement comment (`% eject`, `% skip`): the jump
    that now does its job, the branch redirected to the same target by jump to jump,
    gets the comment if it belongs to the same statement or to the statement directly
    containing it (the `if` around the `eject`), and has no comment of its own."""
    if not removed.source or removed.target is None:
        return code
    owners = {removed.stmt, removed.outer} - {0}
    for index, instr in enumerate(code):
        if (instr.op in BRANCHES and instr.target == removed.target and not instr.source
                and instr.stmt in owners):
            return code[:index] + [replace(instr, source=removed.source)] + code[index + 1:]
    return code


def unreachable_blocks(code: list[Instr]) -> tuple[list[Instr], list[str]]:
    """Remove labelled blocks nobody can reach, repeatedly (removing one block can make
    another label unused)."""
    changes: list[str] = []
    while True:
        # Only jumps and calls target a label. (A LABEL pseudo-instruction keeps its own
        # name as a label operand, so `Instr.target` would return it; skip those.)
        targets = {instr.target for instr in code
                   if not instr.is_label and instr.target is not None}
        found = _removable_block(code, targets)
        if found is None:
            return code, changes
        start, end = found
        removed = code[start:end]
        code = code[:start] + code[end:]
        for instr in removed:
            code = _move_comment(instr, code)
        changes.append(f"unreachable code: removed {removed[0].operands[0].name}")


def _same_register(instr: Instr) -> bool:
    first, second = instr.operands[0], instr.operands[1]
    return first.mode == "reg" and second.mode == "reg" and first.number == second.number


def machine_idiom(code: list[Instr]) -> tuple[list[Instr], list[str]]:
    """ADD Ri, Ri, #1 -> INC Ri; SUB Ri, Ri, #1 and ADD Ri, Ri, #-1 -> DEC Ri: the
    target's cheaper special instructions (the replaced instruction's `%` comment stays)."""
    result: list[Instr] = []
    changes: list[str] = []
    for instr in code:
        value = None
        if instr.op in ("ADD", "SUB") and len(instr.operands) == 3:
            value = _immediate(instr, 2)
        if _is_int(value) and value in (1, -1) and _same_register(instr):
            up = (instr.op == "ADD") == (value == 1)
            new = replace(instr, op="INC" if up else "DEC", operands=instr.operands[:1])
            changes.append(f"machine idiom: {instr.text()} -> {new.text()}")
            instr = new
        result.append(instr)
    return result, changes


# The lecture's characteristics of peephole optimization, in the order the rules run.
CHARACTERISTICS = [
    ("redundant load/store", "ST x, R0 then LD R0, x: the load is dropped"),
    ("flow of control", "jump to jump (BR L1 where L1: BR L2 becomes BR L2); jump to next"),
    ("unreachable code", "after BR, RET or HALT up to the next label; unused labelled blocks"),
    ("algebraic simplification", "ADD/SUB Rd, Rs, #0 and MUL/DIV Rd, Rs, #1 become MOV"),
    ("strength reduction", "MUL Rd, Rs, #2 becomes ADD Rd, Rs, Rs; #2^k becomes SHL"),
    ("machine idiom", "ADD Ri, Ri, #1 becomes INC Ri; SUB Ri, Ri, #1 becomes DEC Ri"),
]

RULES = [redundant_load_store, jump_to_jump, jump_to_next, unreachable, unreachable_blocks,
         algebraic, strength_reduction, machine_idiom]


def peephole(code: list[Instr]) -> tuple[list[Instr], list[str]]:
    """Apply every rule until nothing changes."""
    changes: list[str] = []
    while True:
        changed = False
        for rule in RULES:
            code, rule_changes = rule(code)
            if rule_changes:
                changes += rule_changes
                changed = True
        if not changed:
            return code, changes
