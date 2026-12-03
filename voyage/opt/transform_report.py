"""Step 3 of `--opt`: one entry per technique that changed a function, in the lecture's
"Code before Optimization | Code after Optimization" form.

PDF phase: Phase 6 (code optimization; comparison of original and optimized code).
Concept: presentation of the transformations with the lecture's classification
(`techniques.py`); no new algorithm.

The entries are read from the pass log: every change a pass records is either
"n: old => new" (a statement rewritten) or "n: removed old" (a statement deleted), which
gives one row each; other notes (a loop's new preheader) are listed under the table.
Changes of the same pass in several rounds are merged into one entry, "(applied in
rounds 1 and 3)". Statements are written with `:=` as in Step 1.
"""

from dataclasses import dataclass

from voyage.opt.pipeline import OptimizationResult
from voyage.opt.techniques import TECHNIQUE_BY_PASS
from voyage.semantic.symbol_view import pipe_table

HEADERS = ["Code before Optimization", "Code after Optimization"]


def assignment_text(text: str) -> str:
    """`T1 = a + b` -> `T1 := a + b` (calls keep their `=`, as in the listing)."""
    parts = []
    for part in text.split("; "):
        if " = " in part and " = call " not in part:
            part = part.replace(" = ", " := ", 1)
        parts.append(part)
    return "; ".join(parts)


def change_row(note: str) -> list[str] | None:
    """[before, after] for "n: old  =>  new" / "n: removed old"; None for other notes."""
    _, _, text = note.partition(": ")
    if "  =>  " in text:
        before, _, after = text.partition("  =>  ")
        return [assignment_text(before), assignment_text(after)]
    if text.startswith("removed "):
        return [assignment_text(text[len("removed "):]), ""]
    return None


def _rounds_text(rounds: list[int]) -> str:
    if len(rounds) < 2:
        return ""
    shown = [str(r) for r in rounds]
    return " (applied in rounds " + ", ".join(shown[:-1]) + " and " + shown[-1] + ")"


@dataclass
class Card:
    """One technique's Step 3 entry for one function."""

    pass_name: str
    title: str              # "Constant folding (applied in rounds 1 and 3)"
    chips: list[str]        # the classification: category, machine, scope, level
    rows: list[list[str]]   # [code before, code after] (after is "" when removed)
    notes: list[str]        # other notes (preheaders, reasons, the lecture's sentence)


def technique_cards(result: OptimizationResult, function: str) -> list[Card]:
    """Every technique that changed `function`, in the order the passes first ran."""
    notes: dict[str, list[str]] = {}
    rounds: dict[str, list[int]] = {}
    for run in result.runs:
        if run.function != function:
            continue
        notes.setdefault(run.pass_name, []).extend(run.changes)
        seen = rounds.setdefault(run.pass_name, [])
        if run.round not in seen:
            seen.append(run.round)
    return [_card(name, notes[name], rounds[name]) for name in notes]


def _card(name: str, notes: list[str], rounds: list[int]) -> Card:
    technique = TECHNIQUE_BY_PASS[name]
    rows = []
    other = []
    for note in notes:
        row = change_row(note)
        if row is None:
            number, _, text = note.partition(": ")
            other.append(text if number.isdigit() else note)
        else:
            rows.append(row)
    chips = [technique.category, f"machine {technique.machine}", technique.scope,
             "compiler level"]
    return Card(name, technique.title + _rounds_text(rounds), chips, rows, other)


def card_lines(card: Card) -> list[str]:
    lines = [f"{card.title}   [{' · '.join(card.chips)}]"]
    if card.rows:
        lines += pipe_table(HEADERS, card.rows)
    return lines + [f"  {text}" for text in card.notes]


def entries_by_pass(result: OptimizationResult, function: str) -> dict[str, list[str]]:
    """pass name -> its entry for `function`, in the order the passes first ran."""
    return {card.pass_name: card_lines(card) for card in technique_cards(result, function)}


def technique_entries(result: OptimizationResult, function: str) -> list[str]:
    """Every technique that changed `function`, in the order the passes first ran."""
    lines: list[str] = []
    for entry in entries_by_pass(result, function).values():
        if lines:
            lines.append("")
        lines += entry
    return lines or ["(nothing to improve)"]
