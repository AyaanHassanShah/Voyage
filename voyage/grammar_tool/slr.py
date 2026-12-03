"""The SLR(1) parsing table.

PDF phase: Phase 3 (SLR(1) parsing table construction).
Concept: Algorithm 4.46, constructing an SLR-parsing table (Dragon Book 4.6.4).

SLR uses the canonical LR(0) collection, but a completed item A -> b. reduces only on the
terminals in FOLLOW(A) instead of on every terminal. That removes the LR(0) conflicts of
the expression grammar G1, but FOLLOW is a property of A everywhere in the grammar, not of
the state, so grammars such as G3 still get a shift/reduce conflict.
"""

from voyage.grammar_tool.first_follow import compute_first, compute_follow
from voyage.grammar_tool.grammar import Grammar
from voyage.grammar_tool.lr0 import Collection, add_lr0_style_reductions, canonical_lr0
from voyage.grammar_tool.lr_table import LRTable, add_shifts_and_gotos


def build_slr_table(grammar: Grammar) -> tuple[LRTable, Collection]:
    augmented = grammar.augmented()
    collection = canonical_lr0(augmented)
    follow = compute_follow(augmented, compute_first(augmented))
    table = LRTable("SLR(1)", augmented, len(collection.states))
    add_shifts_and_gotos(table, collection.transitions)
    add_lr0_style_reductions(table, collection,
                             lambda head: augmented.sorted_symbols(follow[head]))
    return table, collection
