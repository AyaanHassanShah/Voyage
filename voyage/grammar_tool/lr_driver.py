"""A generic shift-reduce driver that runs any of the four LR tables, with a trace.

PDF phase: Phase 3 (bottom-up shift-reduce parsing).
Concept: Algorithm 4.44, the LR-parsing algorithm (Dragon Book 4.6.3).

The stack holds states (with the grammar symbols shown between them). With state s on
top and input terminal a: ACTION[s, a] = shift t pushes a and t; reduce A -> b pops |b|
symbol/state pairs and pushes A and GOTO[top, A]; accept ends with success; an empty
cell is a syntax error. The driver is the same for LR(0), SLR(1), CLR(1) and LALR(1):
only the table changes.
"""

from dataclasses import dataclass

from voyage.grammar_tool.grammar import END_MARKER
from voyage.grammar_tool.lr_table import LRTable

MAX_STEPS = 10_000


@dataclass
class LRStep:
    stack: str
    remaining: str
    action: str


def lr_parse(table: LRTable, tokens: list[str]) -> tuple[bool, list[LRStep]]:
    """Parse `tokens` (terminals, without $). Returns (accepted, trace)."""
    if table.conflicts():
        raise ValueError(f"the {table.method} table has conflicts; it cannot drive a parser")
    grammar = table.grammar
    states = [0]
    symbols: list[str] = []
    remaining = list(tokens) + [END_MARKER]
    position = 0
    steps: list[LRStep] = []
    for _ in range(MAX_STEPS):
        shown = [str(states[0])]
        for symbol, state in zip(symbols, states[1:]):
            shown += [symbol, str(state)]
        step = LRStep(" ".join(shown), " ".join(remaining[position:]), "")
        steps.append(step)
        current = remaining[position]
        actions = table.action.get((states[-1], current), [])
        if not actions:
            step.action = f"error: no action for state {states[-1]} on {current}"
            return False, steps
        action = actions[0]
        if action.kind == "shift":
            step.action = f"shift {action.target}"
            symbols.append(current)
            states.append(action.target)
            position += 1
        elif action.kind == "reduce":
            production = grammar.productions[action.target]
            step.action = f"reduce by {production}"
            count = len(production.body)
            if count > 0:
                del states[-count:]
                del symbols[-count:]
            states.append(table.goto[(states[-1], production.head)])
            symbols.append(production.head)
        else:
            step.action = "accept"
            return True, steps
    raise RuntimeError("LR parser did not stop")
