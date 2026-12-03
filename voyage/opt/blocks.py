"""Basic blocks: leaders and the partition of a function's instructions.

PDF phase: Phase 6 (basic block identification).
Concept: Algorithm 8.5, partitioning three-address instructions into basic blocks
(Dragon Book 8.4.1).

Leaders are: the first instruction; every label (the target of some jump); and the
instruction right after a jump or a return. A basic block runs from a leader up to, but
not including, the next leader: control enters only at its first instruction and leaves
only at its last. The function's `end` marker stays in the block of the instruction
before it, so it is never separated from the function.
"""

from dataclasses import dataclass

from voyage.ir.tac import Quad
from voyage.opt.defuse import ends_block


@dataclass
class BasicBlock:
    index: int          # 0-based position in the function; printed as B1, B2, ...
    start: int          # index of the block's first instruction in the function
    quads: list[Quad]

    @property
    def name(self) -> str:
        return f"B{self.index + 1}"

    @property
    def label(self) -> str | None:
        if self.quads and self.quads[0].op == "label":
            return self.quads[0].result.text
        return None


def find_leaders(quads: list[Quad]) -> list[int]:
    leaders = {0} if quads else set()
    for position, quad in enumerate(quads):
        if quad.op == "label":
            leaders.add(position)
        following = position + 1
        if ends_block(quad) and following < len(quads) and quads[following].op != "end":
            leaders.add(following)
    return sorted(leaders)


def basic_blocks(quads: list[Quad]) -> list[BasicBlock]:
    leaders = find_leaders(quads)
    blocks = []
    for number, start in enumerate(leaders):
        stop = leaders[number + 1] if number + 1 < len(leaders) else len(quads)
        blocks.append(BasicBlock(number, start, quads[start:stop]))
    return blocks


def flatten(blocks: list[BasicBlock]) -> list[Quad]:
    return [quad for block in blocks for quad in block.quads]
