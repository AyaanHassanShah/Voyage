"""The Step 1 name (B1, B2, ...) of the block every instruction belongs to.

PDF phase: Phase 6 (basic blocks; one numbering in all of `--opt`).
Concept: the lecture's basic blocks (leader rules 1-3, `control_flow.py`) used as the
only visible numbering. The optimizer's own blocks (`cfg.py`) are finer (every label
starts one) and stay internal.

`BlockNames(base)` numbers the blocks of the code the passes start from, exactly as Step
1 prints it. Each instruction of that code gets its block: a statement its own, a label
or a hidden instruction (`alloc`, a default value) the block of the next statement.
Passes rewrite the code, so for an instruction of a later version the name is found from
the instruction itself if it is unchanged, otherwise from the nearest unchanged
instruction or known label before it (a jump before it means the next block).
"""

from voyage.ir.tac import Quad
from voyage.opt.control_flow import Block, analyse
from voyage.opt.defuse import ends_block


class BlockNames:
    def __init__(self, base: list[Quad]) -> None:
        self.flow = analyse(base)
        self.blocks: list[Block] = self.flow.blocks
        self.statement_ids: set[int] = set()
        self.block_of_id: dict[int, int] = {}
        self.block_of_label: dict[str, int] = {}
        statement_block = {id(s.quad): b.index for b in self.blocks for s in b.statements}
        pending: list[Quad] = []
        for quad in base:
            if id(quad) in statement_block:
                index = statement_block[id(quad)]
                self.statement_ids.add(id(quad))
                self._assign(quad, index)
                for waiting in pending:
                    self._assign(waiting, index)
                pending = []
            else:
                pending.append(quad)
        for waiting in pending:                      # after the last statement
            self._assign(waiting, len(self.blocks))

    def _assign(self, quad: Quad, index: int) -> None:
        self.block_of_id[id(quad)] = index
        if quad.op == "label":
            self.block_of_label.setdefault(quad.result.text, index)

    def index(self, quads: list[Quad], position: int) -> int:
        """The Step 1 block number of quads[position] (quads may be a later version)."""
        for p in range(position, -1, -1):
            quad = quads[p]
            if quad.op == "label" and quad.result.text in self.block_of_label:
                return self.block_of_label[quad.result.text]
            if id(quad) in self.block_of_id:
                found = self.block_of_id[id(quad)]
                if p < position and ends_block(quad):
                    return min(found + 1, len(self.blocks))
                return found
        return 1

    def name(self, quads: list[Quad], position: int) -> str:
        return f"B{self.index(quads, position)}"

    def statement_range(self, index: int) -> str:
        """`(4)` or `(4)–(9)`: the statements of Step 1 block `index`."""
        statements = self.blocks[index - 1].statements
        first, last = statements[0].number, statements[-1].number
        return f"({first})" if first == last else f"({first})–({last})"
