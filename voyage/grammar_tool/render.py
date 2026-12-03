"""Markdown rendering of every grammar-tool artifact: grammars, FIRST/FOLLOW, LL(1)
tables, item sets, ACTION/GOTO tables, precedence relations, traces and parse trees.

PDF phase: Phase 3 (parsing table construction, presented for the report).
Concept: presentation only; the tables follow the layouts of the Dragon Book figures.

Every function returns a list of lines. Grammar symbols are printed as code spans so
that symbols such as `*` and `|` are not taken as markdown formatting. Rows and columns
follow grammar order, so the output is identical on every run.
"""

from voyage.grammar_tool.grammar import EPSILON, Grammar
from voyage.grammar_tool.lr0 import Collection
from voyage.grammar_tool.lr_table import LRTable
from voyage.grammar_tool.op_precedence import DISPLAY, Relations


def code(text: str) -> str:
    return f"`{text}`"


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def md_table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(_cell(h) for h in headers) + " |",
             "|" + "---|" * len(headers)]
    for row in rows:
        lines.append("| " + " | ".join(_cell(cell) for cell in row) + " |")
    return lines


def symbol_set(grammar: Grammar, symbols: set[str]) -> str:
    return "{ " + ", ".join(code(s) for s in grammar.sorted_symbols(symbols)) + " }"


def grammar_block(grammar: Grammar) -> list[str]:
    return ["```"] + grammar.to_lines() + ["```"]


def numbered_productions(grammar: Grammar) -> list[str]:
    rows = [[str(number), code(str(p))] for number, p in enumerate(grammar.productions)]
    return md_table(["#", "Production"], rows)


def first_follow_table(grammar: Grammar, first: dict, follow: dict) -> list[str]:
    rows = [[code(head), symbol_set(grammar, first[head]), symbol_set(grammar, follow[head])]
            for head in grammar.nonterminals]
    return md_table(["Nonterminal", "FIRST", "FOLLOW"], rows)


def ll1_table(table) -> list[str]:
    grammar = table.grammar
    rows = []
    for head in grammar.nonterminals:
        row = [code(head)]
        for terminal in table.columns:
            productions = table.cells.get((head, terminal), [])
            row.append(" / ".join(code(str(p)) for p in productions))
        rows.append(row)
    return md_table(["M"] + [code(t) for t in table.columns], rows)


def ll1_conflicts(table) -> list[str]:
    found = table.conflicts()
    if not found:
        return ["No conflicts: the grammar is LL(1)."]
    lines = [f"{len(found)} conflict(s): the grammar is not LL(1)."]
    for head, terminal, productions in found:
        alternatives = " and ".join(code(str(p)) for p in productions)
        lines.append(f"- M[{code(head)}, {code(terminal)}] holds {alternatives}")
    return lines


def steps_table(steps: list, stack_title: str = "Stack (top at right)") -> list[str]:
    rows = [[str(n), code(s.stack), code(s.remaining), s.action]
            for n, s in enumerate(steps, start=1)]
    return md_table(["Step", stack_title, "Input", "Action"], rows)


def item_text(grammar: Grammar, number: int, dot: int) -> str:
    production = grammar.productions[number]
    symbols = list(production.body)
    symbols.insert(dot, ".")
    return f"{production.head} -> {' '.join(symbols)}"


def _state_items(grammar: Grammar, items: list[tuple]) -> list[str]:
    """LR(0) items one per line; LR(1) items grouped by core with lookaheads a/b."""
    if not items or len(items[0]) == 2:
        return [item_text(grammar, number, dot) for number, dot in items]
    lookaheads: dict[tuple[int, int], list[str]] = {}
    for number, dot, lookahead in items:
        lookaheads.setdefault((number, dot), []).append(lookahead)
    return [f"[{item_text(grammar, number, dot)}, {'/'.join(found)}]"
            for (number, dot), found in lookaheads.items()]


def item_sets(collection: Collection, merged: list[list[int]] | None = None) -> list[str]:
    grammar = collection.grammar
    lines: list[str] = []
    for state, items in enumerate(collection.states):
        title = f"**I{state}**"
        if merged is not None and len(merged[state]) > 1:
            sources = " + ".join(f"I{n}" for n in merged[state])
            title += f" (merged from LR(1) states {sources})"
        lines += [title, "", "```"] + _state_items(grammar, items) + ["```"]
        moves = [f"{code(symbol)} -> I{target}" for (source, symbol), target
                 in collection.transitions.items() if source == state]
        if moves:
            lines += ["goto: " + ", ".join(moves), ""]
        else:
            lines.append("")
    return lines


def lr_table(table: LRTable) -> list[str]:
    headers = ["State"] + [code(t) for t in table.terminals] + [code(n) for n in table.nonterminals]
    rows = []
    for state in range(table.state_count):
        row = [str(state)]
        for terminal in table.terminals:
            actions = table.action.get((state, terminal), [])
            row.append(" / ".join(action.short() for action in actions))
        for nonterminal in table.nonterminals:
            target = table.goto.get((state, nonterminal))
            row.append("" if target is None else str(target))
        rows.append(row)
    return md_table(headers, rows)


def lr_conflicts(table: LRTable) -> list[str]:
    found = table.conflicts()
    if not found:
        return [f"No conflicts: the grammar is {table.method}."]
    lines = [f"{len(found)} conflict(s): the grammar is not {table.method}."]
    for conflict in found:
        actions = " / ".join(action.short() for action in conflict.actions)
        lines.append(f"- state {conflict.state} on {code(conflict.symbol)}: "
                     f"{conflict.kind} ({actions})")
    return lines


def leading_trailing_table(grammar: Grammar, leading: dict, trailing: dict) -> list[str]:
    rows = [[code(head), symbol_set(grammar, leading[head]), symbol_set(grammar, trailing[head])]
            for head in grammar.nonterminals]
    return md_table(["Nonterminal", "LEADING", "TRAILING"], rows)


def precedence_table(grammar: Grammar, relations: Relations) -> list[str]:
    symbols = list(grammar.terminals) + ["$"]
    rows = []
    for left in symbols:
        row = [code(left)]
        for right in symbols:
            found = relations.get((left, right), set())
            row.append(" ".join(DISPLAY[r] for r in sorted(found)))
        rows.append(row)
    return md_table(["left \\ right"] + [code(s) for s in symbols], rows)


def tree_block(tree) -> list[str]:
    return ["```"] + tree.lines() + ["```"]


def epsilon_note() -> str:
    return f"`{EPSILON}` is the empty string; `$` marks the end of the input."
