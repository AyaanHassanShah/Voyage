"""LR(0) items, closure and goto, the canonical LR(0) collection and the LR(0) table.

PDF phase: Phase 3 (LR(0) parsing table construction).
Concept: closure and goto for LR(0) items and the canonical LR(0) collection (Dragon
Book 4.6.2, figures 4.32 and 4.33).

An item is a production with a dot: (production number, dot position). CLOSURE adds
B -> .g for every item with the dot before B, repeatedly. GOTO(I, X) moves the dot over X
in the items of I that allow it, then takes the closure. Starting from CLOSURE({S' ->
.S}), every new GOTO result is a new state; states are numbered in the order they are
found, visiting each state's symbols in the order they appear after a dot, which gives
the textbook numbering. In the LR(0) table every completed item A -> b. reduces on every
terminal, which is why LR(0) tables have conflicts so often.
"""

from dataclasses import dataclass
from typing import Callable

from voyage.grammar_tool.grammar import END_MARKER, Grammar
from voyage.grammar_tool.lr_table import Action, LRTable, add_shifts_and_gotos

Item = tuple[int, int]   # (production number, dot position)


@dataclass
class Collection:
    """A canonical collection of item sets and its transitions. Items are LR(0)
    (production, dot) pairs or LR(1) (production, dot, lookahead) triples."""

    grammar: Grammar                          # the augmented grammar
    states: list[list[tuple]]
    transitions: dict[tuple[int, str], int]


def symbol_after_dot(grammar: Grammar, item: tuple) -> str | None:
    body = grammar.productions[item[0]].body
    if item[1] < len(body):
        return body[item[1]]
    return None


def symbols_after_dots(grammar: Grammar, items: list[tuple]) -> list[str]:
    """The symbols that follow a dot in `items`, without repeats, in item order."""
    symbols: list[str] = []
    for item in items:
        symbol = symbol_after_dot(grammar, item)
        if symbol is not None and symbol not in symbols:
            symbols.append(symbol)
    return symbols


def closure0(grammar: Grammar, kernel: list[Item]) -> list[Item]:
    items = list(kernel)
    seen = set(items)   # the list keeps the textbook order, the set makes lookups fast
    index = 0
    while index < len(items):
        symbol = symbol_after_dot(grammar, items[index])
        index += 1
        if symbol is None or not grammar.is_nonterminal(symbol):
            continue
        for number, production in enumerate(grammar.productions):
            if production.head == symbol and (number, 0) not in seen:
                items.append((number, 0))
                seen.add((number, 0))
    return items


def goto0(grammar: Grammar, items: list[Item], symbol: str) -> list[Item]:
    moved = [(number, dot + 1) for number, dot in items
             if symbol_after_dot(grammar, (number, dot)) == symbol]
    return closure0(grammar, moved)


def build_collection(grammar: Grammar, start_state: list[tuple],
                     goto: Callable[[list[tuple], str], list[tuple]]) -> Collection:
    """The canonical-collection loop shared by LR(0) and LR(1): breadth-first from the
    closed start state, numbering states in the order they are discovered."""
    states = [start_state]
    keys = {frozenset(states[0]): 0}
    transitions: dict[tuple[int, str], int] = {}
    index = 0
    while index < len(states):
        for symbol in symbols_after_dots(grammar, states[index]):
            target = goto(states[index], symbol)
            key = frozenset(target)
            if key not in keys:
                keys[key] = len(states)
                states.append(target)
            transitions[(index, symbol)] = keys[key]
        index += 1
    return Collection(grammar, states, transitions)


def canonical_lr0(grammar: Grammar) -> Collection:
    """The canonical LR(0) collection of `grammar` (which must already be augmented)."""
    start = closure0(grammar, [(0, 0)])
    return build_collection(grammar, start, lambda items, symbol: goto0(grammar, items, symbol))


def add_lr0_style_reductions(table: LRTable, collection: Collection,
                             reduce_on) -> None:
    """For every completed item A -> b. add accept (for S' -> S.) or reduce on the
    terminals given by `reduce_on(head)`; this is where LR(0) and SLR differ."""
    grammar = collection.grammar
    for state, items in enumerate(collection.states):
        for number, dot in items:
            production = grammar.productions[number]
            if dot != len(production.body):
                continue
            if number == 0:
                table.add_action(state, END_MARKER, Action("accept"))
            else:
                for terminal in reduce_on(production.head):
                    table.add_action(state, terminal, Action("reduce", number))


def build_lr0_table(grammar: Grammar) -> tuple[LRTable, Collection]:
    augmented = grammar.augmented()
    collection = canonical_lr0(augmented)
    table = LRTable("LR(0)", augmented, len(collection.states))
    add_shifts_and_gotos(table, collection.transitions)
    all_terminals = list(augmented.terminals) + [END_MARKER]
    add_lr0_style_reductions(table, collection, lambda head: all_terminals)
    return table, collection
