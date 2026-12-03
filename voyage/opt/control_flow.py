"""Control flow analysis in the lecture format: numbered three-address code, leaders,
basic blocks and the flow graph (Step 1 of `--opt`).

PDF phase: Phase 6 (basic block identification, control-flow graph construction).
Concept: the rules for identifying basic blocks (Lecture 13: rule 1, the first statement;
rule 2, the target of a jump; rule 3, the statement after a jump), the flow graph, and
back edges found with dominators (Dragon Book 8.4, 9.6).

A function's TAC is numbered as statements (1), (2), ...; labels are not statements, so a
jump names the statement after its label (`goto (3)`, `If i > T1 goto (12)`), and `:=`
marks an assignment as in the lecture. Hidden instructions of the `--tac` listing
(`begin`, `end`, `alloc`, default initializations) are not statements; `print` is
`param` and `call print, 1`. Leaders follow rules 1-3 (a `return` counts as a jump for
rule 3), every leader starts a block B1, B2, ..., and each block's last statement gives
its edges (fall-through first, then the jump target). This view only describes the
code; the optimizer itself works on the quads.
"""

from dataclasses import dataclass, field

from voyage.ir.tac import RELATIONAL, Quad

HIDDEN = {"begin", "end", "alloc"}


@dataclass
class Statement:
    number: int
    text: str                   # `i := 0`, `If i > T1 goto (12)`, `param x`, ...
    quad: Quad
    kind: str                   # "goto", "branch", "return" or "plain"
    target: int | None = None   # the statement a goto/branch jumps to


@dataclass
class Leader:
    number: int
    rules: list[int]
    reasons: list[str]


@dataclass
class Block:
    index: int                  # 1-based: B1, B2, ...
    statements: list[Statement]
    successors: list[int] = field(default_factory=list)

    @property
    def name(self) -> str:
        return f"B{self.index}"


@dataclass
class ControlFlow:
    statements: list[Statement]
    leaders: list[Leader]
    blocks: list[Block]
    edges: list[tuple[int, int, bool]]   # (source block, target block, back edge)


# --- numbering ------------------------------------------------------------------------

def _pieces(quad: Quad) -> list[str]:
    """The statement texts one instruction becomes (print is two calls)."""
    if quad.op == "print":
        return [f"param {quad.arg1}", "call print, 1"]
    if quad.op == "println":
        return ["call println, 0"]
    if quad.op == "read":
        return [f"{quad.result} = call read_{quad.arg1.value[0]}, 0"]
    return [""]


def _kind(quad: Quad) -> str:
    if quad.op == "goto":
        return "goto"
    if quad.op in ("iftrue", "iffalse") or (quad.op.startswith("if") and quad.op[2:] in RELATIONAL):
        return "branch"
    if quad.op == "return":
        return "return"
    return "plain"


def _text(quad: Quad, piece: str, target: int | None) -> str:
    if piece:
        return piece
    op, a, b = quad.op, quad.arg1, quad.arg2
    if op == "goto":
        return f"goto ({target})"
    if op == "iftrue":
        return f"If {a} goto ({target})"
    if op == "iffalse":
        return f"IfFalse {a} goto ({target})"
    if op.startswith("if") and op[2:] in RELATIONAL:
        return f"If {a} {op[2:]} {b} goto ({target})"
    if op in ("param", "call", "return", "boundscheck"):
        return quad.text()
    return quad.text().replace(" = ", " := ", 1)    # assignments, as in the lecture


def numbered_statements(quads: list[Quad]) -> list[Statement]:
    """Number the statements; a label names the first statement after it (or the last
    statement, the function's `return`, when nothing follows it)."""
    entries: list[tuple[Quad, str]] = []
    label_at: dict[str, int] = {}
    waiting: list[str] = []
    for quad in quads:
        if quad.op in HIDDEN or quad.note == "default":
            continue
        if quad.op == "label":
            waiting.append(quad.result.text)
            continue
        for piece in _pieces(quad):
            entries.append((quad, piece))
            for name in waiting:
                label_at[name] = len(entries)
            waiting = []
    for name in waiting:
        label_at[name] = len(entries)
    statements = []
    for number, (quad, piece) in enumerate(entries, start=1):
        kind = _kind(quad) if not piece else "plain"
        target = label_at.get(quad.result.text) if kind in ("goto", "branch") else None
        statements.append(Statement(number, _text(quad, piece, target), quad, kind, target))
    return statements


# --- leaders and blocks -----------------------------------------------------------------

def _list_numbers(numbers: list[int]) -> str:
    """(4), "(4) and (11)", "(2), (4) and (11)"."""
    shown = [f"({n})" for n in numbers]
    if len(shown) == 1:
        return shown[0]
    return ", ".join(shown[:-1]) + " and " + shown[-1]


def find_leaders(statements: list[Statement]) -> list[Leader]:
    """Rule 1: the first statement; rule 2: the target of a jump; rule 3: the statement
    right after a jump (or a return)."""
    jumped_from: dict[int, list[int]] = {}
    for s in statements:
        if s.target is not None:
            jumped_from.setdefault(s.target, []).append(s.number)
    leaders = []
    for s in statements:
        rules, reasons = [], []
        if s.number == 1:
            rules.append(1)
            reasons.append("first statement")
        if s.number in jumped_from:
            sources = jumped_from[s.number]
            word = "jump" if len(sources) == 1 else "jumps"
            rules.append(2)
            reasons.append(f"target of the {word} in {_list_numbers(sources)}")
        before = statements[s.number - 2] if s.number > 1 else None
        if before is not None and before.kind != "plain":
            rules.append(3)
            word = "return" if before.kind == "return" else "jump"
            reasons.append(f"follows the {word} in ({before.number})")
        if rules:
            leaders.append(Leader(s.number, rules, reasons))
    return leaders


def _successors(block: Block, blocks: list[Block], block_of: dict[int, int]) -> list[int]:
    last = block.statements[-1]
    following = block.index + 1 if block.index < len(blocks) else None
    if last.kind == "goto":
        return [block_of[last.target]]
    if last.kind == "return":
        return []
    targets = [following] if following is not None else []
    if last.kind == "branch" and block_of[last.target] not in targets:
        targets.append(block_of[last.target])
    return targets


def _reachable(blocks: list[Block]) -> set[int]:
    reachable = {1}
    pending = [1]
    while pending:
        for successor in blocks[pending.pop() - 1].successors:
            if successor not in reachable:
                reachable.add(successor)
                pending.append(successor)
    return reachable


def _dominators(blocks: list[Block], reachable: set[int]) -> dict[int, set[int]]:
    """dom[B] = the blocks on every path from B1 to B, by iterating to a fixed point
    (Dragon Book 9.6.1); an unreachable block is dominated only by itself."""
    predecessors: dict[int, list[int]] = {b.index: [] for b in blocks}
    for block in blocks:
        for successor in block.successors:
            predecessors[successor].append(block.index)
    dom = {}
    for block in blocks:
        dom[block.index] = set(reachable) if block.index in reachable else {block.index}
    dom[1] = {1}
    changed = True
    while changed:
        changed = False
        for index in sorted(reachable - {1}):
            preds = [p for p in predecessors[index] if p in reachable]
            new = set(dom[preds[0]]) if preds else set()
            for pred in preds[1:]:
                new &= dom[pred]
            new.add(index)
            if new != dom[index]:
                dom[index] = new
                changed = True
    return dom


def analyse(quads: list[Quad]) -> ControlFlow:
    """Statements, leaders, blocks and edges of one function."""
    statements = numbered_statements(quads)
    leaders = find_leaders(statements)
    starts = [leader.number for leader in leaders]
    blocks = []
    for index, start in enumerate(starts, start=1):
        end = starts[index] if index < len(starts) else len(statements) + 1
        blocks.append(Block(index, statements[start - 1:end - 1]))
    block_of = {s.number: b.index for b in blocks for s in b.statements}
    for block in blocks:
        block.successors = _successors(block, blocks, block_of)
    reachable = _reachable(blocks)
    dom = _dominators(blocks, reachable)
    edges = []
    for block in blocks:
        for target in block.successors:
            # A back edge goes to a block that dominates its source.
            back = block.index in reachable and target in dom[block.index]
            edges.append((block.index, target, back))
    return ControlFlow(statements, leaders, blocks, edges)
