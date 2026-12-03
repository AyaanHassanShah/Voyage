"""LL(1) parsing table, conflict report and table-driven predictive parser.

PDF phase: Phase 3 (LL(1) parsing).
Concept: Algorithm 4.31 (construction of a predictive parsing table) and Algorithm 4.34
(table-driven predictive parsing) of the Dragon Book.

For each production A -> a: put it in M[A, x] for every terminal x in FIRST(a); if a
can derive eps, also for every x in FOLLOW(A) (including $). A cell with two or more
productions is a conflict: the grammar is not LL(1). The parser keeps a stack of grammar
symbols (with $ at the bottom). If the top is a terminal it must match the input; if it
is a nonterminal A, the cell M[A, next input] says which production to expand, and its
body is pushed in reverse so its first symbol is on top.
"""

from dataclasses import dataclass

from voyage.grammar_tool.first_follow import compute_first, compute_follow, first_of_sequence
from voyage.grammar_tool.grammar import END_MARKER, EPSILON, Grammar, Production

MAX_STEPS = 10_000   # a guard against an endless loop on a broken table


@dataclass
class LL1Table:
    grammar: Grammar
    first: dict[str, set[str]]
    follow: dict[str, set[str]]
    cells: dict[tuple[str, str], list[Production]]

    @property
    def columns(self) -> list[str]:
        return list(self.grammar.terminals) + [END_MARKER]

    def conflicts(self) -> list[tuple[str, str, list[Production]]]:
        """Every cell holding more than one production, in table order."""
        found = []
        for head in self.grammar.nonterminals:
            for terminal in self.columns:
                productions = self.cells.get((head, terminal), [])
                if len(productions) > 1:
                    found.append((head, terminal, productions))
        return found


def build_ll1_table(grammar: Grammar) -> LL1Table:
    first = compute_first(grammar)
    follow = compute_follow(grammar, first)
    cells: dict[tuple[str, str], list[Production]] = {}

    def put(head: str, terminal: str, production: Production) -> None:
        entry = cells.setdefault((head, terminal), [])
        if production not in entry:
            entry.append(production)

    for production in grammar.productions:
        body_first = first_of_sequence(grammar, production.body, first)
        for terminal in body_first - {EPSILON}:
            put(production.head, terminal, production)
        if EPSILON in body_first:
            for terminal in follow[production.head]:
                put(production.head, terminal, production)
    return LL1Table(grammar, first, follow, cells)


@dataclass
class ParseStep:
    """One row of a parser trace (shared by the LL(1) and operator-precedence parsers)."""

    stack: str
    remaining: str
    action: str


def _show(symbols: list[str]) -> str:
    return " ".join(symbols)


def ll1_parse(table: LL1Table, tokens: list[str]) -> tuple[bool, list[ParseStep]]:
    """Algorithm 4.34 on `tokens` (terminals, without $). Returns (accepted, trace)."""
    if table.conflicts():
        raise ValueError(f"grammar {table.grammar.name} is not LL(1); fix the conflicts first")
    grammar = table.grammar
    stack = [END_MARKER, grammar.start]
    remaining = list(tokens) + [END_MARKER]
    position = 0
    steps: list[ParseStep] = []
    for _ in range(MAX_STEPS):
        top = stack[-1]
        current = remaining[position]
        step = ParseStep(_show(stack), _show(remaining[position:]), "")
        steps.append(step)
        if top == END_MARKER and current == END_MARKER:
            step.action = "accept"
            return True, steps
        if not grammar.is_nonterminal(top):
            if top == current:
                step.action = f"match {current}"
                stack.pop()
                position += 1
                continue
            step.action = f"error: expected {top}"
            return False, steps
        productions = table.cells.get((top, current))
        if not productions:
            step.action = f"error: no entry M[{top}, {current}]"
            return False, steps
        production = productions[0]
        step.action = f"output {production}"
        stack.pop()
        stack.extend(reversed(production.body))
    raise RuntimeError("LL(1) parser did not stop")
