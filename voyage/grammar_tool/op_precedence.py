"""Operator-precedence parsing: LEADING and TRAILING sets, the precedence relation table
and the shift-reduce parser driven by it.

PDF phase: Phase 3 (operator precedence parsing).
Concept: operator-precedence grammars and parsing (Dragon Book 1st ed. 4.6; Aho-Ullman
LEADING/TRAILING construction of the relations <., =. and .>).

LEADING(A) holds the terminals that can be the first terminal of a string derived from A,
TRAILING(A) the last ones. For each production, adjacent terminals (or terminals with one
nonterminal between them) get =.; a terminal before a nonterminal B gets <. with every
terminal in LEADING(B); every terminal in TRAILING(B) gets .> with a terminal after B;
$ <. LEADING(start) and TRAILING(start) .> $. The parser compares the topmost terminal
on its stack with the next input terminal: <. or =. means shift, .> means reduce (pop
the handle back to the terminal that was <. its successor). As in the textbook, all
nonterminals look the same to this parser, so reductions push a generic N.
"""

from dataclasses import dataclass

from voyage.grammar_tool.grammar import END_MARKER, Grammar
from voyage.grammar_tool.ll1 import ParseStep

LESS, EQUAL, GREATER = "<", "=", ">"
DISPLAY = {LESS: "⋖", EQUAL: "≐", GREATER: "⋗"}
NONTERMINAL = "N"
MAX_STEPS = 10_000

Relations = dict[tuple[str, str], set[str]]


def leading_sets(grammar: Grammar) -> dict[str, set[str]]:
    leading: dict[str, set[str]] = {head: set() for head in grammar.nonterminals}
    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            body = production.body
            if not body:
                continue
            addition: set[str] = set()
            if not grammar.is_nonterminal(body[0]):
                addition.add(body[0])                       # A -> a ...
            else:
                addition |= leading[body[0]]                # A -> B ...
                if len(body) > 1 and not grammar.is_nonterminal(body[1]):
                    addition.add(body[1])                   # A -> B a ...
            if not addition <= leading[production.head]:
                leading[production.head] |= addition
                changed = True
    return leading


def trailing_sets(grammar: Grammar) -> dict[str, set[str]]:
    trailing: dict[str, set[str]] = {head: set() for head in grammar.nonterminals}
    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            body = production.body
            if not body:
                continue
            addition: set[str] = set()
            if not grammar.is_nonterminal(body[-1]):
                addition.add(body[-1])                      # A -> ... a
            else:
                addition |= trailing[body[-1]]              # A -> ... B
                if len(body) > 1 and not grammar.is_nonterminal(body[-2]):
                    addition.add(body[-2])                  # A -> ... a B
            if not addition <= trailing[production.head]:
                trailing[production.head] |= addition
                changed = True
    return trailing


def operator_grammar_problems(grammar: Grammar) -> list[str]:
    """An operator grammar has no eps-productions and no two adjacent nonterminals."""
    problems = []
    for production in grammar.productions:
        if not production.body:
            problems.append(f"{production}: empty production")
        for left, right in zip(production.body, production.body[1:]):
            if grammar.is_nonterminal(left) and grammar.is_nonterminal(right):
                problems.append(f"{production}: adjacent nonterminals {left} {right}")
    return problems


def precedence_relations(grammar: Grammar) -> Relations:
    leading = leading_sets(grammar)
    trailing = trailing_sets(grammar)
    relations: Relations = {}

    def add(left: str, right: str, relation: str) -> None:
        relations.setdefault((left, right), set()).add(relation)

    for production in grammar.productions:
        body = production.body
        for i in range(len(body) - 1):
            x, y = body[i], body[i + 1]
            x_terminal = not grammar.is_nonterminal(x)
            y_terminal = not grammar.is_nonterminal(y)
            if x_terminal and y_terminal:
                add(x, y, EQUAL)
            if i + 2 < len(body) and x_terminal and not y_terminal \
                    and not grammar.is_nonterminal(body[i + 2]):
                add(x, body[i + 2], EQUAL)                    # a B b, as in ( E )
            if x_terminal and not y_terminal:
                for terminal in leading[y]:
                    add(x, terminal, LESS)
            if not x_terminal and y_terminal:
                for terminal in trailing[x]:
                    add(terminal, y, GREATER)
    for terminal in leading[grammar.start]:
        add(END_MARKER, terminal, LESS)
    for terminal in trailing[grammar.start]:
        add(terminal, END_MARKER, GREATER)
    return relations


def relation_conflicts(relations: Relations) -> list[tuple[str, str, set[str]]]:
    return [(left, right, found) for (left, right), found in sorted(relations.items())
            if len(found) > 1]


def _topmost_terminal(stack: list[str]) -> str:
    for symbol in reversed(stack):
        if symbol != NONTERMINAL:
            return symbol
    raise RuntimeError("the operator-precedence stack lost its $")


def _relation(relations: Relations, left: str, right: str) -> str | None:
    found = relations.get((left, right), set())
    if len(found) != 1:
        return None   # no relation (or a conflict): the parser reports an error
    return next(iter(found))


def op_precedence_parse(relations: Relations,
                        tokens: list[str]) -> tuple[bool, list[ParseStep], list[str]]:
    """Parse `tokens` with the precedence relations. Returns (accepted, trace, handles
    reduced in order, each written like `N + N`)."""
    if relation_conflicts(relations):
        raise ValueError("the precedence relations have conflicts; this is not an "
                         "operator-precedence grammar")
    stack = [END_MARKER]
    remaining = list(tokens) + [END_MARKER]
    position = 0
    steps: list[ParseStep] = []
    handles: list[str] = []
    for _ in range(MAX_STEPS):
        top = _topmost_terminal(stack)
        current = remaining[position]
        step = ParseStep(" ".join(stack), " ".join(remaining[position:]), "")
        steps.append(step)
        if top == END_MARKER and current == END_MARKER:
            step.action = "accept"
            return True, steps, handles
        relation = _relation(relations, top, current)
        if relation in (LESS, EQUAL):
            step.action = f"{top} {DISPLAY[relation]} {current}: shift"
            stack.append(current)
            position += 1
        elif relation == GREATER:
            handle = _pop_handle(relations, stack)
            if handle is None:
                step.action = "error: no handle on the stack"
                return False, steps, handles
            handles.append(handle)
            step.action = f"{top} {DISPLAY[GREATER]} {current}: reduce {handle}"
        else:
            step.action = f"error: no relation between {top} and {current}"
            return False, steps, handles
    raise RuntimeError("operator-precedence parser did not stop")


def _pop_handle(relations: Relations, stack: list[str]) -> str | None:
    """Pop symbols until the topmost remaining terminal is <. the last terminal popped,
    then also take the nonterminal just below (the left operand), and push N."""
    popped: list[str] = []
    while True:
        if len(stack) <= 1:
            return None
        symbol = stack.pop()
        popped.insert(0, symbol)
        if symbol != NONTERMINAL:
            below = _topmost_terminal(stack)
            if _relation(relations, below, symbol) == LESS:
                break
    while stack[-1] == NONTERMINAL:
        popped.insert(0, stack.pop())
    stack.append(NONTERMINAL)
    return " ".join(popped)
