"""The LALR(1) table, built by merging canonical LR(1) states with identical cores.

PDF phase: Phase 3 (LALR(1) parsing table construction).
Concept: Algorithm 4.59, an easy but space-consuming LALR table construction (Dragon
Book 4.7.4): construct the LR(1) collection, merge sets with the same core, union the
lookaheads.

The core of an LR(1) state is its set of LR(0) items (the items without lookaheads).
States with the same core are merged into one LALR state whose items carry the union of
the lookaheads; GOTO is well defined after merging because states with equal cores have
successors with equal cores. Merging never adds a shift/reduce conflict that the LR(1)
table did not have, but it can create a reduce/reduce conflict (grammar G4).
The result also records which LR(1) states were merged, for the report.
"""

from dataclasses import dataclass

from voyage.grammar_tool.clr import canonical_lr1, fill_lr1_table
from voyage.grammar_tool.grammar import Grammar
from voyage.grammar_tool.lr0 import Collection
from voyage.grammar_tool.lr_table import LRTable


@dataclass
class LALRResult:
    table: LRTable
    collection: Collection          # the merged item sets
    lr1_state_count: int
    merged: list[list[int]]         # for each LALR state, the LR(1) states it came from


def _core(items: list[tuple]) -> frozenset:
    return frozenset((number, dot) for number, dot, _ in items)


def merge_lr1_states(lr1: Collection) -> tuple[Collection, list[list[int]]]:
    """Group LR(1) states by core (groups numbered by their first member) and merge."""
    group_of_core: dict[frozenset, int] = {}
    members: list[list[int]] = []
    new_number: list[int] = []
    for state, items in enumerate(lr1.states):
        core = _core(items)
        if core not in group_of_core:
            group_of_core[core] = len(members)
            members.append([])
        members[group_of_core[core]].append(state)
        new_number.append(group_of_core[core])

    merged_states: list[list[tuple]] = []
    for group in members:
        items: list[tuple] = []
        seen: set[tuple] = set()
        for state in group:
            for item in lr1.states[state]:
                if item not in seen:
                    items.append(item)
                    seen.add(item)
        merged_states.append(items)

    transitions = {(new_number[state], symbol): new_number[target]
                   for (state, symbol), target in lr1.transitions.items()}
    return Collection(lr1.grammar, merged_states, transitions), members


def build_lalr_table(grammar: Grammar) -> LALRResult:
    augmented = grammar.augmented()
    lr1 = canonical_lr1(augmented)
    collection, members = merge_lr1_states(lr1)
    table = LRTable("LALR(1)", augmented, len(collection.states))
    fill_lr1_table(table, collection)
    return LALRResult(table, collection, len(lr1.states), members)
