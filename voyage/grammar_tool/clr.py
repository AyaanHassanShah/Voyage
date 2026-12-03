"""Canonical LR(1) items, the canonical LR(1) collection and the CLR(1) table.

PDF phase: Phase 3 (CLR(1) parsing table construction).
Concept: closure and goto for LR(1) items (Dragon Book 4.7.2, figure 4.40) and
Algorithm 4.56, construction of canonical-LR parsing tables.

An LR(1) item [A -> a.Bb, x] carries a lookahead terminal x. CLOSURE adds [B -> .g, y]
for every y in FIRST(b x): the terminals that can really follow B in this context. A
completed item [A -> a., x] reduces only on its own lookahead x. Because lookaheads are
part of the state, the collection can be much larger than the LR(0) one, but it splits
exactly the states that SLR confuses.
"""

from voyage.grammar_tool.first_follow import FirstSets, compute_first, first_of_sequence
from voyage.grammar_tool.grammar import END_MARKER, Grammar
from voyage.grammar_tool.lr0 import Collection, build_collection, symbol_after_dot
from voyage.grammar_tool.lr_table import Action, LRTable, add_shifts_and_gotos

Item1 = tuple[int, int, str]   # (production number, dot position, lookahead)


def closure1(grammar: Grammar, kernel: list[Item1], first: FirstSets) -> list[Item1]:
    items = list(kernel)
    seen = set(items)   # the list keeps a stable order, the set makes lookups fast
    index = 0
    while index < len(items):
        number, dot, lookahead = items[index]
        index += 1
        symbol = symbol_after_dot(grammar, (number, dot))
        if symbol is None or not grammar.is_nonterminal(symbol):
            continue
        rest = grammar.productions[number].body[dot + 1:] + (lookahead,)
        lookaheads = grammar.sorted_symbols(first_of_sequence(grammar, rest, first))
        for other, production in enumerate(grammar.productions):
            if production.head != symbol:
                continue
            for terminal in lookaheads:
                item = (other, 0, terminal)
                if item not in seen:
                    items.append(item)
                    seen.add(item)
    return items


def goto1(grammar: Grammar, items: list[Item1], symbol: str, first: FirstSets) -> list[Item1]:
    moved = [(number, dot + 1, lookahead) for number, dot, lookahead in items
             if symbol_after_dot(grammar, (number, dot)) == symbol]
    return closure1(grammar, moved, first)


def canonical_lr1(grammar: Grammar) -> Collection:
    """The canonical LR(1) collection of `grammar` (which must already be augmented)."""
    first = compute_first(grammar)   # computed once; CLOSURE needs it for every item
    start = closure1(grammar, [(0, 0, END_MARKER)], first)
    return build_collection(grammar, start,
                            lambda items, symbol: goto1(grammar, items, symbol, first))


def fill_lr1_table(table: LRTable, collection: Collection) -> None:
    """Shifts and gotos from the transitions; reduce on each completed item's lookahead."""
    add_shifts_and_gotos(table, collection.transitions)
    grammar = collection.grammar
    for state, items in enumerate(collection.states):
        for number, dot, lookahead in items:
            if dot != len(grammar.productions[number].body):
                continue
            if number == 0:
                table.add_action(state, END_MARKER, Action("accept"))
            else:
                table.add_action(state, lookahead, Action("reduce", number))


def build_clr_table(grammar: Grammar) -> tuple[LRTable, Collection]:
    augmented = grammar.augmented()
    collection = canonical_lr1(augmented)
    table = LRTable("CLR(1)", augmented, len(collection.states))
    fill_lr1_table(table, collection)
    return table, collection
