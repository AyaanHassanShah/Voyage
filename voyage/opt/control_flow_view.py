"""The control flow analysis printed as in Lecture 13: numbered statements, the leader
table with `→ Leader k`, one reason per leader, the block sentences and the flow graph.

PDF phase: Phase 6 (basic blocks and flow graph, presented for `--opt` and chapter 6).
Concept: presentation of `control_flow.py` (rules 1-3 for leaders, flow graph, back
edges); no new algorithm.

Every function returns lines. The leader table numbers its rows `1.`, `2.`, ...
(right-aligned) and puts `→ Leader k` in one column; ranges are written "statement
(12)", "statements (1) and (2)" or "statements (5)–(11)". The compact graph chains a
block into its successor when that successor is the next block (`B1 → B2 → {B3, B4}`).
"""

from voyage.opt.control_flow import Block, ControlFlow, Statement

MIN_TEXT_WIDTH = 21   # the lecture's column for `→ Leader k`


def format_numbered(statements: list[Statement]) -> list[str]:
    """`(1)  i := 0` ... `(12) return`."""
    width = len(f"({len(statements)})")
    return [f"{'(' + str(s.number) + ')':<{width}} {s.text}" for s in statements]


def format_leader_table(flow: ControlFlow) -> list[str]:
    leader_numbers = {leader.number: k for k, leader in enumerate(flow.leaders, start=1)}
    width = len(str(len(flow.statements)))
    text_width = max([MIN_TEXT_WIDTH] + [len(s.text) + 1 for s in flow.statements])
    rows = []
    for s in flow.statements:
        row = f"{s.number:>{width}}.  {s.text}"
        if s.number in leader_numbers:
            row = f"{s.number:>{width}}.  {s.text:<{text_width}}→ Leader {leader_numbers[s.number]}"
        rows.append(row)
    return rows


def _rules_text(rules: list[int]) -> str:
    if len(rules) == 1:
        return f"rule {rules[0]}"
    shown = [str(rule) for rule in rules]
    return "rules " + ", ".join(shown[:-1]) + " and " + shown[-1]


def format_reasons(flow: ControlFlow) -> list[str]:
    return [f"Statement ({leader.number}) is a leader by {_rules_text(leader.rules)} "
            f"({'; '.join(leader.reasons)})." for leader in flow.leaders]


def statement_range(block: Block) -> str:
    first, last = block.statements[0].number, block.statements[-1].number
    if first == last:
        return f"statement ({first})"
    if last == first + 1:
        return f"statements ({first}) and ({last})"
    return f"statements ({first})–({last})"


def format_sentences(flow: ControlFlow) -> list[str]:
    return [f"Basic block {block.index} includes {statement_range(block)}."
            for block in flow.blocks]


def format_boxes(flow: ControlFlow) -> list[str]:
    """Each block with its numbered statements: `B1: (1) i := 0`."""
    lines = []
    for block in flow.blocks:
        prefix = f"{block.name}: "
        for position, s in enumerate(block.statements):
            start = prefix if position == 0 else " " * len(prefix)
            lines.append(f"{start}({s.number}) {s.text}")
    return lines


def edges_text(flow: ControlFlow) -> str:
    if not flow.edges:
        return "edges: none"
    shown = [f"B{source} → B{target}" + (" (back edge)" if back else "")
             for source, target, back in flow.edges]
    return "edges: " + ", ".join(shown)


def _successors_text(block: Block) -> str:
    if len(block.successors) == 1:
        return f"B{block.successors[0]}"
    return "{" + ", ".join(f"B{s}" for s in block.successors) + "}"


def compact_graph(flow: ControlFlow) -> str:
    """Block names only: `B1 → B2 → {B3, B4}; B3 → B2`."""
    done: set[int] = set()
    chains = []
    for block in flow.blocks:
        if block.index in done or not block.successors:
            continue
        chain = block.name
        current = block
        while True:
            done.add(current.index)
            chain += f" → {_successors_text(current)}"
            following = current.successors[0]
            if (len(current.successors) == 1 and following == current.index + 1
                    and following not in done and flow.blocks[following - 1].successors):
                current = flow.blocks[following - 1]
                continue
            break
        chains.append(chain)
    return "; ".join(chains) if chains else "(a single block)"


def control_flow_lines(flow: ControlFlow) -> list[str]:
    """Step 1 of `--opt` for one version of a function's code (without the DAGs)."""
    lines = ["Three-address code (numbered):"]
    lines += [f"  {line}" for line in format_numbered(flow.statements)]
    lines.append("Leaders:")
    lines += [f"  {line}" for line in format_leader_table(flow)]
    lines += [f"  {line}" for line in format_reasons(flow) + format_sentences(flow)]
    lines.append("Flow graph:")
    lines += [f"  {line}" for line in format_boxes(flow)]
    lines += [f"  {edges_text(flow)}", f"  graph: {compact_graph(flow)}"]
    return lines
