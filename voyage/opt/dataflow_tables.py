"""Step 2 of `--opt`: the data-flow analyses the optimizer uses, as one table per
analysis with a row per Step 1 basic block (Lectures 13-14, "Data flow analysis").

PDF phase: Phase 6 (global optimization using data flow across the CFG).
Concept: the iterative data-flow framework (Dragon Book 9.2): reaching definitions
(gen, kill, in, out), live variables (use, def, in, out), available expressions
(e_gen, e_kill, in, out) and available copies (c_gen, c_kill, in, out).

The sets come from the same GEN/KILL sets and solutions the passes compute
(`dataflow.py`) on the code the passes start from. The optimizer's own blocks are finer
(a label also starts one); the consecutive ones that make up a Step 1 block are merged:
in of the first, out of the last, and the gen/kill (use/def) sets combined in order, as
for one longer block. A definition is written `(n) x`; entry definitions and
declarations (except of arrays) are left out and a note says so. Long sets are wrapped
inside their cell.
"""

from voyage.ir.tac import Operand, Quad
from voyage.opt.block_names import BlockNames
from voyage.opt.cfg import CFG, build_cfg
from voyage.opt.control_flow import numbered_statements
from voyage.opt.dataflow import (
    Solution, available_copies, available_expressions, copy_step, expression_step,
    live_sets, live_variables, must_sets, reaching_definitions, reaching_sets,
)
from voyage.opt.defuse import expression_key, global_operands

UNARY_TEXT = {"neg": "- {a}", "not": "not {a}"}
SET_WIDTH = 60
REACHING_NOTE = [
    "Every variable also has an entry definition (its value when the function starts); "
    "those are not listed.",
    "Declarations (alloc and default values) are listed only for arrays: a (declaration).",
]


def statement_numbers(quads: list[Quad]) -> dict[int, int]:
    """id(quad) -> its (first) statement number in Step 1."""
    numbers: dict[int, int] = {}
    for statement in numbered_statements(quads):
        numbers.setdefault(id(statement.quad), statement.number)
    return numbers


def set_lines(items: list[str], width: int = SET_WIDTH) -> list[str]:
    """`{a, b, c}` on one line, or over several lines of at most about `width`."""
    if not items:
        return ["∅"]
    lines: list[str] = []
    current = "{"
    for number, item in enumerate(items):
        piece = item + ("}" if number == len(items) - 1 else ",")
        if current not in ("{", " ") and len(current) + 1 + len(piece) > width:
            lines.append(current)
            current = " "
        current += piece if current in ("{", " ") else " " + piece
    lines.append(current)
    return lines


def wrapped_table(headers: list[str], rows: list[list[list[str]]]) -> list[str]:
    """`| a | b |` rows whose cells may hold several lines; columns padded to fit."""
    table = [[[h] for h in headers]] + rows
    widths = [max(len(line) for row in table for line in row[i]) for i in range(len(headers))]
    lines = []
    for row in table:
        for k in range(max(len(cell) for cell in row)):
            cells = [(cell[k] if k < len(cell) else "").ljust(widths[i])
                     for i, cell in enumerate(row)]
            lines.append("| " + " | ".join(cells) + " |")
    return lines


def _forward(members: list[int], gen: list[set], kill: list[set]) -> tuple[set, set]:
    """gen/kill of consecutive blocks run one after the other (out = gen ∪ (in − kill))."""
    total_gen, total_kill = set(gen[members[0]]), set(kill[members[0]])
    for b in members[1:]:
        total_gen = gen[b] | (total_gen - kill[b])
        total_kill = total_kill | kill[b]
    return total_gen, total_kill - total_gen


def _backward(members: list[int], use: list[set], define: list[set]) -> tuple[set, set]:
    """use/def of consecutive blocks (use: read before written; def: written first)."""
    total_use, total_def = set(use[members[-1]]), set(define[members[-1]])
    for b in reversed(members[:-1]):
        total_use = use[b] | (total_use - define[b])
        total_def = define[b] | (total_def - use[b])
    return total_use, total_def


class Tables:
    def __init__(self, quads: list[Quad]) -> None:
        self.quads = quads
        self.cfg: CFG = build_cfg(quads)
        self.globals = global_operands(quads)
        self.numbers = statement_numbers(quads)
        self.names = BlockNames(quads)
        # Step 1 block number -> the optimizer's blocks that make it up, in order.
        self.groups: dict[int, list[int]] = {}
        for block in self.cfg.blocks:
            self.groups.setdefault(self.names.index(quads, block.start), []).append(block.index)

    def _has_statement(self, block_index: int) -> bool:
        block = self.cfg.blocks[block_index]
        return any(id(q) in self.names.statement_ids for q in block.quads)

    def _ends(self, members: list[int]) -> tuple[int, int]:
        """The first and last member with a statement (in and out are read there)."""
        working = [b for b in members if self._has_statement(b)] or members
        return working[0], working[-1]

    def _table(self, headers: list[str], first: list[set], second: list[set],
               solution: Solution, show, forward: bool) -> list[str]:
        rows = []
        for index in sorted(self.groups):
            members = self.groups[index]
            if forward:
                a, b = _forward(members, first, second)
            else:
                a, b = _backward(members, first, second)
            start, end = self._ends(members)
            label = f"B{index} {self.names.statement_range(index)}"
            rows.append([[label], show(a), show(b), show(solution.inn[start]),
                         show(solution.out[end])])
        return wrapped_table(headers, rows)

    def _definition(self, definition: tuple[int, Operand]) -> tuple[int, str] | None:
        position, variable = definition
        if position < 0:
            return None                                  # entry definition: in the note
        quad = self.quads[position]
        number = self.numbers.get(id(quad))
        if number is not None:
            return (number, f"({number}) {variable.text}")
        if quad.op == "alloc" and quad.arg1.value[1] is not None:
            return (10 ** 5 + position, f"{variable.text} (declaration)")
        return None

    def _definitions(self, items: set) -> list[str]:
        shown = [d for d in (self._definition(item) for item in items) if d is not None]
        return set_lines([text for _, text in sorted(shown)])

    def reaching(self) -> list[str]:
        gen, kill, _ = reaching_sets(self.cfg, self.quads, self.globals)
        solution = reaching_definitions(self.cfg, self.quads, self.globals)
        return REACHING_NOTE + self._table(["Block", "gen", "kill", "in", "out"], gen, kill,
                                             solution, self._definitions, True)

    def live(self) -> list[str]:
        use, define = live_sets(self.cfg, self.globals)
        solution = live_variables(self.cfg, self.globals)

        def names(items: set) -> list[str]:
            return set_lines(sorted(v.text for v in items))
        return self._table(["Block", "use", "def", "in", "out"], use, define, solution, names,
                           False)

    def expressions(self) -> list[str]:
        universe = {expression_key(q) for q in self.quads if expression_key(q) is not None}
        gen, kill = must_sets(self.cfg, expression_step(self.globals), universe)
        solution = available_expressions(self.cfg, self.quads, self.globals)

        def texts(items: set) -> list[str]:
            return set_lines(sorted(expression_text(key) for key in items))
        return self._table(["Block", "e_gen", "e_kill", "in", "out"], gen, kill, solution,
                           texts, True)

    def copies(self) -> list[str]:
        universe = {(q.result, q.arg1) for q in self.quads
                    if q.op == "copy" and q.arg1.is_variable and q.arg1 != q.result}
        gen, kill = must_sets(self.cfg, copy_step(self.globals), universe)
        solution = available_copies(self.cfg, self.quads, self.globals)

        def texts(items: set) -> list[str]:
            return set_lines(sorted(f"{x.text} = {y.text}" for x, y in items))
        return self._table(["Block", "c_gen", "c_kill", "in", "out"], gen, kill, solution,
                           texts, True)


def expression_text(key: tuple) -> str:
    """`a + b`, `- a`, `real(a)` for an expression key (op, arg1, arg2)."""
    op, a, b = key
    if b is not None:
        return f"{a} {op} {b}"
    if op in UNARY_TEXT:
        return UNARY_TEXT[op].format(a=a)
    return f"{op}({a})"


def data_flow_tables(quads: list[Quad]) -> list[str]:
    """The four tables, each under its name, with the passes that use it."""
    tables = Tables(quads)
    sections = [
        ("Reaching definitions (constant propagation, loop optimization)", tables.reaching()),
        ("Live variables (dead code elimination, loop optimization)", tables.live()),
        ("Available expressions (common subexpression elimination)", tables.expressions()),
        ("Available copies (copy propagation)", tables.copies()),
    ]
    lines: list[str] = []
    for title, table in sections:
        lines += [title] + table
    return lines
