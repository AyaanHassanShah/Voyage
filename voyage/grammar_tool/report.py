"""Views of each parsing technique for `--tables` and the files written by `--report`.

PDF phase: Phase 3 (demonstrating every parsing technique with its tables).
Concept: presentation of the grammar tool's results (no new algorithm here).

A view runs one technique on one demo grammar and returns markdown lines: the LL(1) view
first removes left recursion and left factors if needed; the recursive-descent view
exists for G1 and G2; the operator-precedence view for the operator grammars G1 and VOY;
the four LR views show the item sets, the ACTION/GOTO table, the conflicts and, when
there are none, a parse trace of the grammar's sample sentence. `--tables NAME --method
M` prints views to the console; `write_tables_report` writes all of them to
`docs/report/tables/`. Chapter 3 itself is assembled in `syntax_chapter.py`.
"""

from pathlib import Path

from voyage.grammar_tool import render
from voyage.grammar_tool.grammar import Grammar
from voyage.grammar_tool.grammars import DESCRIPTIONS, GRAMMAR_NAMES, SAMPLE_INPUTS, get_grammar
from voyage.grammar_tool.lalr import build_lalr_table
from voyage.grammar_tool.ll1 import build_ll1_table, ll1_parse
from voyage.grammar_tool.lr0 import build_lr0_table
from voyage.grammar_tool.lr_driver import lr_parse
from voyage.grammar_tool.clr import build_clr_table
from voyage.grammar_tool.op_precedence import (
    leading_sets, op_precedence_parse, operator_grammar_problems, precedence_relations,
    relation_conflicts, trailing_sets,
)
from voyage.grammar_tool.recursive_descent import PARSERS, recursive_descent
from voyage.grammar_tool.slr import build_slr_table
from voyage.grammar_tool.transforms import (
    eliminate_left_recursion, is_left_recursive, left_factor, needs_left_factoring,
)

METHODS = ["ll1", "lr0", "slr", "clr", "lalr"]
OPERATOR_GRAMMARS = ["G1", "VOY"]


def sample_tokens(name: str) -> list[str]:
    return SAMPLE_INPUTS[name.upper()].split()


def prepare_for_ll1(grammar: Grammar) -> tuple[Grammar, list[str]]:
    """Remove left recursion, then left factor, as needed. Returns the grammar and
    markdown lines describing each step."""
    lines: list[str] = []
    if is_left_recursive(grammar):
        grammar, log = eliminate_left_recursion(grammar)
        lines += ["Left recursion eliminated (Algorithm 4.19):", ""]
        lines += [f"- {render.code(entry)}" for entry in log] + [""]
    if needs_left_factoring(grammar):
        grammar, log = left_factor(grammar)
        lines += ["Left factored (Algorithm 4.21):", ""]
        lines += [f"- {render.code(entry)}" for entry in log] + [""]
    if lines:
        lines += ["Grammar used for LL(1):", ""] + render.grammar_block(grammar) + [""]
    else:
        lines += ["The grammar has no left recursion and no common prefixes; "
                  "it is used as it is.", ""]
    return grammar, lines


def view_ll1(name: str, show_transforms: bool = True) -> list[str]:
    """The LL(1) analysis of a grammar. With show_transforms=False the steps of left-
    recursion elimination and left factoring are left out (chapter 3 shows them in an
    earlier section); only the resulting grammar is printed."""
    grammar, lines = prepare_for_ll1(get_grammar(name))
    if not show_transforms:
        lines = ["Grammar used for LL(1):", ""] + render.grammar_block(grammar) + [""]
    table = build_ll1_table(grammar)
    lines += ["FIRST and FOLLOW:", ""]
    lines += render.first_follow_table(grammar, table.first, table.follow) + [""]
    lines += ["LL(1) table:", ""] + render.ll1_table(table) + [""]
    lines += render.ll1_conflicts(table) + [""]
    if not table.conflicts():
        accepted, steps = ll1_parse(table, sample_tokens(name))
        lines += [f"Predictive parse of {render.code(SAMPLE_INPUTS[name])} "
                  f"({'accepted' if accepted else 'rejected'}):", ""]
        lines += render.steps_table(steps) + [""]
    return lines


def view_recursive_descent(name: str) -> list[str]:
    if name not in PARSERS:
        return ["Recursive descent is shown for G1 and G2 only.", ""]
    tree, trace, error = recursive_descent(name, sample_tokens(name))
    lines = [f"Hand-written parser in `voyage/grammar_tool/recursive_descent.py`, run on "
             f"{render.code(SAMPLE_INPUTS[name])}.", "", "Call trace:", "", "```"]
    lines += trace + ["```", ""]
    if tree is None:
        lines += [f"Rejected: {error}", ""]
    else:
        lines += ["Parse tree:", ""] + render.tree_block(tree) + [""]
    return lines


def view_operator_precedence(name: str) -> list[str]:
    grammar = get_grammar(name)
    problems = operator_grammar_problems(grammar)
    if problems:
        return ["Not an operator grammar:", ""] + [f"- {p}" for p in problems] + [""]
    relations = precedence_relations(grammar)
    lines = ["LEADING and TRAILING:", ""]
    lines += render.leading_trailing_table(grammar, leading_sets(grammar), trailing_sets(grammar))
    lines += ["", "Precedence relations (row terminal, then column terminal):", ""]
    lines += render.precedence_table(grammar, relations) + [""]
    conflicts = relation_conflicts(relations)
    if conflicts:
        lines += [f"{len(conflicts)} cell(s) hold more than one relation, so this is not "
                  "an operator-precedence grammar:", ""]
        lines += [f"- {render.code(left)} and {render.code(right)}: "
                  + " and ".join(render.DISPLAY[r] for r in sorted(found))
                  for left, right, found in conflicts]
        return lines + [""]
    accepted, steps, handles = op_precedence_parse(relations, sample_tokens(name))
    lines += [f"Parse of {render.code(SAMPLE_INPUTS[name])} "
              f"({'accepted' if accepted else 'rejected'}); handles reduced: "
              + ", ".join(render.code(h) for h in handles), ""]
    lines += render.steps_table(steps, "Stack (N = any nonterminal)") + [""]
    return lines


def build_lr(name: str, method: str):
    """(table, collection, merged groups or None) for one LR method."""
    grammar = get_grammar(name)
    if method == "lr0":
        table, collection = build_lr0_table(grammar)
        return table, collection, None
    if method == "slr":
        table, collection = build_slr_table(grammar)
        return table, collection, None
    if method == "clr":
        table, collection = build_clr_table(grammar)
        return table, collection, None
    result = build_lalr_table(grammar)
    return result.table, result.collection, result.merged


def view_lr(name: str, method: str) -> list[str]:
    table, collection, merged = build_lr(name, method)
    lines = [f"{table.state_count} states.", ""]
    if merged is not None:
        groups = [group for group in merged if len(group) > 1]
        lines += [f"Built from {sum(len(g) for g in merged)} canonical LR(1) states; "
                  f"{len(groups)} group(s) with equal cores were merged:"]
        lines += ["- " + " + ".join(f"I{n}" for n in g) for g in groups] + [""]
    lines += ["Numbered productions (reduce rN uses these numbers):", ""]
    lines += render.numbered_productions(table.grammar) + [""]
    lines += ["Item sets:", ""] + render.item_sets(collection, merged)
    lines += [f"{table.method} ACTION and GOTO table:", ""] + render.lr_table(table) + [""]
    lines += render.lr_conflicts(table) + [""]
    if not table.conflicts():
        accepted, steps = lr_parse(table, sample_tokens(name))
        lines += [f"Shift-reduce parse of {render.code(SAMPLE_INPUTS[name])} "
                  f"({'accepted' if accepted else 'rejected'}):", ""]
        lines += render.steps_table(steps, "Stack (states and symbols)") + [""]
    return lines


TITLES = {"ll1": "LL(1)", "lr0": "LR(0)", "slr": "SLR(1)", "clr": "CLR(1)", "lalr": "LALR(1)",
          "rd": "Recursive descent", "opprec": "Operator precedence"}


def view(name: str, view_name: str) -> list[str]:
    if view_name == "ll1":
        body = view_ll1(name)
    elif view_name == "rd":
        body = view_recursive_descent(name)
    elif view_name == "opprec":
        body = view_operator_precedence(name)
    else:
        body = view_lr(name, view_name)
    return [f"## {name}: {TITLES[view_name]}", ""] + body


def views_for(name: str, method: str) -> list[str]:
    """The view names `--tables NAME --method M` shows."""
    if method != "all":
        return [method]
    names = ["ll1"]
    if name in PARSERS:
        names.append("rd")
    if name in OPERATOR_GRAMMARS:
        names.append("opprec")
    return names + ["lr0", "slr", "clr", "lalr"]


def render_tables(name: str, method: str) -> list[str]:
    """Console output of `--tables NAME --method M`."""
    key = name.upper()
    grammar = get_grammar(key)
    lines = [f"# Grammar {key}: {DESCRIPTIONS[key]}", ""] + render.grammar_block(grammar) + [""]
    for view_name in views_for(key, method):
        lines += view(key, view_name)
    return lines


def write_tables_report(tables_dir: Path) -> list[Path]:
    """Write `tables/NAME_VIEW.md` for every grammar and applicable view."""
    tables_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name in GRAMMAR_NAMES:
        grammar = get_grammar(name)
        header = [f"# Grammar {name}: {DESCRIPTIONS[name]}", "",
                  "*Generated by `python voy.py --report`; do not edit by hand.*", ""]
        header += render.grammar_block(grammar) + ["", render.epsilon_note(), ""]
        for view_name in views_for(name, "all"):
            path = tables_dir / f"{name}_{view_name}.md"
            text = "\n".join(header + view(name, view_name)) + "\n"
            path.write_text(text, encoding="utf-8", newline="\n")
            written.append(path)
    return written
