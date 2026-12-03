"""The control-flow graph of a function: blocks, edges, reachability, printing and DOT.

PDF phase: Phase 6 (control-flow graph construction).
Concept: flow graphs (Dragon Book 8.4.3).

There is an edge from block B to block C if C can run right after B: B ends with a jump
to C's label, or B ends with a conditional jump (both the target and the next block), or
B does not end with a jump or return and C follows it. A `return` has no successor. Block
0 is the entry. `--cfg` prints the blocks with their edges and writes the graph in
Graphviz DOT form to build/cfg.dot.
"""

from dataclasses import dataclass

from voyage.ir.tac import Quad, TACFunction
from voyage.opt.blocks import BasicBlock, basic_blocks


@dataclass
class CFG:
    blocks: list[BasicBlock]
    successors: list[list[int]]
    predecessors: list[list[int]]

    def reachable(self) -> set[int]:
        if not self.blocks:
            return set()
        seen = {0}
        pending = [0]
        while pending:
            block = pending.pop()
            for successor in self.successors[block]:
                if successor not in seen:
                    seen.add(successor)
                    pending.append(successor)
        return seen


def _block_successors(blocks: list[BasicBlock], label_block: dict[str, int],
                      block: BasicBlock) -> list[int]:
    real = [q for q in block.quads if q.op != "end"]
    last = real[-1] if real else None
    following = block.index + 1 if block.index + 1 < len(blocks) else None
    if last is not None and last.op == "goto":
        return [label_block[last.result.text]]
    if last is not None and last.op == "return":
        return []
    targets = []
    if last is not None and last.op.startswith("if"):
        targets.append(label_block[last.result.text])
    if following is not None and following not in targets:
        targets.append(following)
    return targets


def build_cfg(quads: list[Quad]) -> CFG:
    blocks = basic_blocks(quads)
    label_block = {block.label: block.index for block in blocks if block.label is not None}
    successors = [_block_successors(blocks, label_block, block) for block in blocks]
    predecessors: list[list[int]] = [[] for _ in blocks]
    for block, targets in enumerate(successors):
        for target in targets:
            predecessors[target].append(block)
    return CFG(blocks, successors, predecessors)


def format_cfg(func: TACFunction) -> list[str]:
    cfg = build_cfg(func.quads)
    lines = [func.header()]
    reachable = cfg.reachable()
    for block in cfg.blocks:
        last = block.start + len(block.quads)
        note = "" if block.index in reachable else "  (unreachable)"
        lines.append(f"  {block.name}: instructions {block.start + 1}-{last}{note}")
        for offset, quad in enumerate(block.quads):
            lines.append(f"    {block.start + offset + 1:>4}  {quad.text()}")
        succ = ", ".join(cfg.blocks[s].name for s in cfg.successors[block.index]) or "exit"
        pred = ", ".join(cfg.blocks[p].name for p in cfg.predecessors[block.index]) or "entry"
        lines.append(f"    predecessors: {pred}; successors: {succ}")
    return lines


def cfg_dot(functions: list[TACFunction]) -> str:
    """All functions' flow graphs as one DOT file, one cluster per function."""
    lines = ["digraph cfg {", "  node [shape=box, fontname=monospace];"]
    for number, func in enumerate(functions):
        cfg = build_cfg(func.quads)
        lines.append(f"  subgraph cluster_{number} {{")
        lines.append(f'    label="{func.name}";')
        for block in cfg.blocks:
            text = "\\l".join(q.text().replace('"', '\\"') for q in block.quads) + "\\l"
            lines.append(f'    f{number}_{block.index} [label="{block.name}\\n{text}"];')
        for block, targets in enumerate(cfg.successors):
            for target in targets:
                lines.append(f"    f{number}_{block} -> f{number}_{target};")
        lines.append("  }")
    lines.append("}")
    return "\n".join(lines) + "\n"
