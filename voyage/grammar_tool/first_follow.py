"""FIRST and FOLLOW sets.

PDF phase: Phase 3 (FIRST and FOLLOW sets).
Concept: computing FIRST and FOLLOW by iterating to a fixed point (Dragon Book 4.4.2).

FIRST(X) is the set of terminals that can begin a string derived from X (plus eps if X
can derive the empty string). For a sequence X1..Xn, take FIRST(X1) without eps, and
continue with X2 only while every symbol so far can vanish. FOLLOW(A) is the set of
terminals that can appear right after A in some sentential form; $ follows the start
symbol. Both are computed by applying the rules to every production repeatedly until
no set changes.
"""

from voyage.grammar_tool.grammar import END_MARKER, EPSILON, Grammar

FirstSets = dict[str, set[str]]


def first_of_sequence(grammar: Grammar, symbols: tuple[str, ...] | list[str],
                      first: FirstSets) -> set[str]:
    """FIRST of a string of grammar symbols. Any symbol that is not a nonterminal
    (including $) counts as a terminal."""
    result: set[str] = set()
    for symbol in symbols:
        if not grammar.is_nonterminal(symbol):
            result.add(symbol)
            return result
        result |= first[symbol] - {EPSILON}
        if EPSILON not in first[symbol]:
            return result
    result.add(EPSILON)   # every symbol could vanish (or the string was empty)
    return result


def compute_first(grammar: Grammar) -> FirstSets:
    first: FirstSets = {head: set() for head in grammar.nonterminals}
    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            addition = first_of_sequence(grammar, production.body, first)
            if not addition <= first[production.head]:
                first[production.head] |= addition
                changed = True
    return first


def compute_follow(grammar: Grammar, first: FirstSets) -> dict[str, set[str]]:
    follow: dict[str, set[str]] = {head: set() for head in grammar.nonterminals}
    follow[grammar.start].add(END_MARKER)
    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            for index, symbol in enumerate(production.body):
                if not grammar.is_nonterminal(symbol):
                    continue
                rest = production.body[index + 1:]
                rest_first = first_of_sequence(grammar, rest, first)
                addition = rest_first - {EPSILON}
                # If what follows B can vanish, whatever follows A also follows B.
                if EPSILON in rest_first:
                    addition |= follow[production.head]
                if not addition <= follow[symbol]:
                    follow[symbol] |= addition
                    changed = True
    return follow
