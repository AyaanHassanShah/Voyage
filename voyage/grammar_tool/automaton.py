"""LR automata as data, as Mermaid flowcharts and as Graphviz DOT (`--automaton`).

PDF phase: Phase 3 (LR(0), SLR(1), CLR(1) and LALR(1) item-set automata).
Concept: the canonical collection of item sets drawn as a DFA whose states are the item
sets and whose edges are GOTO(I, X) (Dragon Book 4.6.2, figure 4.31; 4.7.4 for LALR).

The automaton is read from the same collection the tables are built from. A node is a
state with its items (LR(1) and LALR(1) items grouped by core with their lookaheads); a
merged LALR state names the LR(1) states it came from. A state holding a completed item
is drawn differently, a state whose table row has a conflict is drawn red, and the
state holding S' -> S . gets an edge on $ to an accept node. Each node also gets a
column, its breadth-first distance from I0, which the SVG drawing uses for layout.
"""

from collections import deque
from dataclasses import dataclass

from voyage.grammar_tool.clr import build_clr_table
from voyage.grammar_tool.grammar import Grammar
from voyage.grammar_tool.lalr import build_lalr_table
from voyage.grammar_tool.lr0 import Collection, build_lr0_table
from voyage.grammar_tool.lr_table import LRTable
from voyage.grammar_tool.render import item_text
from voyage.grammar_tool.slr import build_slr_table

AUTOMATON_METHODS = ["lr0", "slr", "clr", "lalr"]


@dataclass
class StateNode:
    number: int
    title: str                 # "I3", or "I3 merged from LR(1) I3 + I6"
    items: list[str]
    merged_from: list[int]     # LALR(1) only: the LR(1) states merged into this one
    complete: bool             # holds a completed item A -> b .
    conflict: bool             # its row of the table has a conflict
    column: int                # breadth-first distance from I0


@dataclass
class Automaton:
    grammar_name: str
    method: str                # "LR(0)", "SLR(1)", "CLR(1)" or "LALR(1)"
    nodes: list[StateNode]
    edges: list[tuple[int, str, int]]   # (source, symbol, target) in discovery order
    accept_state: int | None


def build_lr_table(grammar: Grammar, method: str) -> tuple[LRTable, Collection,
                                                          list[list[int]] | None]:
    """(table, collection, LALR merge groups or None) for one method on any grammar."""
    if method == "lr0":
        table, collection = build_lr0_table(grammar)
        return table, collection, None
    if method == "slr":
        table, collection = build_slr_table(grammar)
        return table, collection, None
    if method == "clr":
        table, collection = build_clr_table(grammar)
        return table, collection, None
    if method == "lalr":
        result = build_lalr_table(grammar)
        return result.table, result.collection, result.merged
    raise ValueError(f"unknown LR method {method!r}; choose one of "
                     f"{', '.join(AUTOMATON_METHODS)}")


def state_item_lines(grammar: Grammar, items: list[tuple]) -> list[str]:
    """LR(0) items one per line; LR(1) items grouped by core: [A -> a . b, x/y]."""
    if not items or len(items[0]) == 2:
        return [item_text(grammar, number, dot) for number, dot in items]
    lookaheads: dict[tuple[int, int], list[str]] = {}
    for number, dot, lookahead in items:
        lookaheads.setdefault((number, dot), []).append(lookahead)
    return [f"[{item_text(grammar, number, dot)}, {'/'.join(found)}]"
            for (number, dot), found in lookaheads.items()]


def _columns(state_count: int, edges: list[tuple[int, str, int]]) -> list[int]:
    """Breadth-first distance of every state from state 0."""
    column = [-1] * state_count
    column[0] = 0
    pending = deque([0])
    while pending:
        state = pending.popleft()
        for source, _, target in edges:
            if source == state and column[target] < 0:
                column[target] = column[state] + 1
                pending.append(target)
    return [c if c >= 0 else 0 for c in column]


def build_automaton(grammar: Grammar, method: str) -> Automaton:
    table, collection, merged = build_lr_table(grammar, method)
    return automaton_from(grammar.name, table, collection, merged)


def automaton_from(grammar_name: str, table: LRTable, collection: Collection,
                   merged: list[list[int]] | None) -> Automaton:
    """The automaton of an LR table already built (its collection and LALR groups)."""
    augmented = collection.grammar
    conflict_states = {conflict.state for conflict in table.conflicts()}
    edges = [(source, symbol, target)
             for (source, symbol), target in collection.transitions.items()]
    columns = _columns(len(collection.states), edges)
    nodes = []
    accept_state = None
    for number, items in enumerate(collection.states):
        members = merged[number] if merged is not None and len(merged[number]) > 1 else []
        title = f"I{number}"
        if members:
            title += " merged from LR(1) " + " + ".join(f"I{m}" for m in members)
        complete = any(item[1] == len(augmented.productions[item[0]].body) for item in items)
        if any(item[0] == 0 and item[1] == 1 for item in items):
            accept_state = number
        nodes.append(StateNode(number, title, state_item_lines(augmented, items), members,
                               complete, number in conflict_states, columns[number]))
    return Automaton(grammar_name, table.method, nodes, edges, accept_state)


# --- Mermaid ----------------------------------------------------------------------------

# Characters that Mermaid would read as syntax or HTML inside a quoted label; each is
# written as Mermaid's entity code #<decimal>; instead. '#' itself comes first.
MERMAID_ESCAPED = "#\"<>&|`"


def mermaid_escape(text: str) -> str:
    return "".join(f"#{ord(ch)};" if ch in MERMAID_ESCAPED else ch for ch in text)


def mermaid_text(automaton: Automaton) -> str:
    """A Mermaid `flowchart LR` of the automaton."""
    lines = ["flowchart LR"]
    for node in automaton.nodes:
        label = "<br/>".join(mermaid_escape(text) for text in [node.title] + node.items)
        lines.append(f'  I{node.number}["{label}"]')
    if automaton.accept_state is not None:
        lines.append('  ACCEPT(("accept"))')
    for source, symbol, target in automaton.edges:
        lines.append(f'  I{source} -->|"{mermaid_escape(symbol)}"| I{target}')
    if automaton.accept_state is not None:
        lines.append(f'  I{automaton.accept_state} -->|"$"| ACCEPT')
    lines += ["  classDef complete fill:#e3f2fd,stroke:#1565c0",
              "  classDef conflict fill:#ffcdd2,stroke:#c62828,stroke-width:2px",
              "  classDef accept fill:#c8e6c9,stroke:#2e7d32"]
    complete = [f"I{n.number}" for n in automaton.nodes if n.complete and not n.conflict]
    conflict = [f"I{n.number}" for n in automaton.nodes if n.conflict]
    if complete:
        lines.append(f"  class {','.join(complete)} complete")
    if conflict:
        lines.append(f"  class {','.join(conflict)} conflict")
    if automaton.accept_state is not None:
        lines.append("  class ACCEPT accept")
    return "\n".join(lines) + "\n"


# --- Graphviz DOT (optional; nothing in Voyage needs Graphviz installed) ----------------

def _dot_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def dot_text(automaton: Automaton) -> str:
    lines = ["digraph automaton {", "  rankdir=LR;",
             '  node [shape=box, fontname="monospace"];']
    for node in automaton.nodes:
        label = "\\l".join(_dot_escape(text) for text in [node.title] + node.items) + "\\l"
        style = ""
        if node.conflict:
            style = ', style=filled, fillcolor="#ffcdd2", color="#c62828"'
        elif node.complete:
            style = ', style=filled, fillcolor="#e3f2fd"'
        lines.append(f'  I{node.number} [label="{label}"{style}];')
    for source, symbol, target in automaton.edges:
        lines.append(f'  I{source} -> I{target} [label="{_dot_escape(symbol)}"];')
    if automaton.accept_state is not None:
        lines.append('  accept [shape=doublecircle, label="accept"];')
        lines.append(f'  I{automaton.accept_state} -> accept [label="$"];')
    lines.append("}")
    return "\n".join(lines) + "\n"


def automaton_data(automaton: Automaton) -> dict:
    """The automaton as JSON-ready data for the interface."""
    nodes = [{"id": f"I{n.number}", "number": n.number, "title": n.title,
              "items": n.items, "merged_from": n.merged_from, "complete": n.complete,
              "conflict": n.conflict, "column": n.column} for n in automaton.nodes]
    edges = [{"source": f"I{s}", "symbol": symbol, "target": f"I{t}"}
             for s, symbol, t in automaton.edges]
    accept = None if automaton.accept_state is None else f"I{automaton.accept_state}"
    return {"method": automaton.method, "nodes": nodes, "edges": edges, "accept": accept}
