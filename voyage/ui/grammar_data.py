"""Every table and the automaton for one grammar, as JSON-ready data (the Tables tab).

PDF phase: Phase 3 (FIRST/FOLLOW, left recursion, left factoring, LL(1), LR(0), SLR(1),
CLR(1), LALR(1), shift-reduce parsing).
Concept: no new algorithm; it runs the grammar toolkit on a demo grammar (G1..G5, VOY)
or on a grammar typed as text, in the format of `voyage/grammar_tool/grammars.py`.

The text is checked first (`grammar_check.py`); problems come back with their line and a
reason, and nothing is built. Otherwise the result holds FIRST and FOLLOW of the grammar
as given, the LL(1) analysis (after left-recursion elimination and left factoring, with
each step), the table of the chosen LR method with its conflicts, the automaton (data,
Mermaid and SVG) and, for a sentence, a predictive and a shift-reduce parse of it when
the tables have no conflicts.
"""

import textwrap

from voyage.grammar_tool.automaton import (
    AUTOMATON_METHODS, automaton_data, automaton_from, build_lr_table, mermaid_text,
)
from voyage.grammar_tool.automaton_svg import automaton_svg
from voyage.grammar_tool.first_follow import compute_first, compute_follow
from voyage.grammar_tool.grammar import Grammar
from voyage.grammar_tool.grammar_check import check_grammar_text
from voyage.grammar_tool.grammars import GRAMMAR_TEXTS, SAMPLE_INPUTS
from voyage.grammar_tool.ll1 import build_ll1_table, ll1_parse
from voyage.grammar_tool.lr_driver import lr_parse
from voyage.grammar_tool.transforms import (
    eliminate_left_recursion, is_left_recursive, left_factor, needs_left_factoring,
)


def first_follow_rows(grammar: Grammar, first: dict, follow: dict) -> list[dict]:
    return [{"nonterminal": head, "first": grammar.sorted_symbols(first[head]),
             "follow": grammar.sorted_symbols(follow[head])}
            for head in grammar.nonterminals]


def _steps(steps: list) -> list[dict]:
    return [{"stack": s.stack, "input": s.remaining, "action": s.action} for s in steps]


def ll1_data(grammar: Grammar, tokens: list[str] | None) -> dict:
    """The LL(1) analysis: transformation steps, FIRST/FOLLOW and the table of the
    transformed grammar, its conflicts, and a predictive parse when there are none."""
    transforms = []
    if is_left_recursive(grammar):
        grammar, log = eliminate_left_recursion(grammar)
        transforms.append({"title": "Left recursion eliminated (Algorithm 4.19)",
                           "log": log, "grammar": grammar.to_lines()})
    if needs_left_factoring(grammar):
        grammar, log = left_factor(grammar)
        transforms.append({"title": "Left factored (Algorithm 4.21)", "log": log,
                           "grammar": grammar.to_lines()})
    table = build_ll1_table(grammar)
    rows = [{"head": head,
             "cells": [[str(p) for p in table.cells.get((head, terminal), [])]
                       for terminal in table.columns]}
            for head in grammar.nonterminals]
    conflicts = [{"head": head, "terminal": terminal, "productions": [str(p) for p in found]}
                 for head, terminal, found in table.conflicts()]
    parse = None
    note = ""
    if tokens is not None and conflicts:
        note = "The grammar is not LL(1), so the predictive parser cannot run."
    elif tokens is not None:
        accepted, steps = ll1_parse(table, tokens)
        parse = {"accepted": accepted, "steps": _steps(steps)}
    return {"transforms": transforms, "grammar": grammar.to_lines(),
            "first_follow": first_follow_rows(grammar, table.first, table.follow),
            "columns": table.columns, "rows": rows, "conflicts": conflicts,
            "parse": parse, "parse_note": note}


def lr_data(grammar: Grammar, method: str, tokens: list[str] | None) -> dict:
    """The ACTION/GOTO table of one LR method, its conflicts, the automaton and a
    shift-reduce parse when the table has no conflicts."""
    table, collection, merged = build_lr_table(grammar, method)
    conflicts = table.conflicts()
    conflict_cells = {(c.state, c.symbol) for c in conflicts}
    rows = []
    for state in range(table.state_count):
        actions = [" / ".join(a.short() for a in table.action.get((state, t), []))
                   for t in table.terminals]
        gotos = ["" if table.goto.get((state, n)) is None else str(table.goto[(state, n)])
                 for n in table.nonterminals]
        rows.append({"state": state, "actions": actions, "gotos": gotos,
                     "conflicts": [(state, t) in conflict_cells for t in table.terminals]})
    automaton = automaton_from(grammar.name, table, collection, merged)
    parse = None
    note = ""
    if tokens is not None and conflicts:
        note = f"The {table.method} table has conflicts, so the parser cannot run."
    elif tokens is not None:
        accepted, steps = lr_parse(table, tokens)
        parse = {"accepted": accepted, "steps": _steps(steps)}
    return {"method": table.method, "states": table.state_count,
            "lr1_states": None if merged is None else sum(len(g) for g in merged),
            "merged": [] if merged is None else [g for g in merged if len(g) > 1],
            "productions": [f"{n}: {p}" for n, p in enumerate(table.grammar.productions)],
            "terminals": table.terminals, "nonterminals": table.nonterminals,
            "rows": rows,
            "conflicts": [{"state": c.state, "symbol": c.symbol, "kind": c.kind,
                           "actions": [a.short() for a in c.actions]} for c in conflicts],
            "automaton": automaton_data(automaton), "mermaid": mermaid_text(automaton),
            "svg": automaton_svg(automaton), "parse": parse, "parse_note": note}


def _error(message: str) -> dict:
    return {"ok": False, "errors": [{"line": 0, "message": message, "text": message}]}


def analyze_grammar(name: str | None, text: str | None, method: str,
                    sentence: str | None) -> dict:
    """Tables and automaton for demo grammar `name`, or for `text` when no name is
    given. `sentence` (terminals separated by spaces) is parsed when given; a demo
    grammar without a sentence uses its sample sentence."""
    if method not in AUTOMATON_METHODS:
        return _error(f"unknown LR method '{method}'; choose one of "
                      f"{', '.join(AUTOMATON_METHODS)}")
    if name:
        key = name.upper()
        if key not in GRAMMAR_TEXTS:
            return _error(f"unknown grammar '{name}'; choose one of "
                          f"{', '.join(GRAMMAR_TEXTS)} or type one")
        text = GRAMMAR_TEXTS[key]
        if sentence is None:
            sentence = SAMPLE_INPUTS[key]
    else:
        key = "custom"
    grammar, problems = check_grammar_text(key, text or "")
    if grammar is None:
        return {"ok": False, "errors": [{"line": p.line, "message": p.message,
                                         "text": p.text()} for p in problems]}
    tokens = sentence.split() if sentence and sentence.strip() else None
    first = compute_first(grammar)
    # Demo grammars are indented in grammars.py; the page shows them flush left.
    return {"ok": True, "name": key, "text": textwrap.dedent(text).strip() + "\n",
            "grammar": grammar.to_lines(),
            "start": grammar.start, "terminals": grammar.terminals,
            "nonterminals": grammar.nonterminals, "sentence": sentence or "",
            "first_follow": first_follow_rows(grammar, first,
                                              compute_follow(grammar, first)),
            "ll1": ll1_data(grammar, tokens), "lr": lr_data(grammar, method, tokens)}
