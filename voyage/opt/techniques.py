"""The optimization techniques in the lecture's terms: name, classification and the
`--opt-only` name of each pass.

PDF phase: Phase 6 (code optimization: classification of the techniques).
Concept: the classification of optimizations (Lectures 13-14): by category
(function-preserving, structure-preserving, algebraic transformation, loop optimization),
by machine dependency (independent / dependent) and by scope (local inside one basic
block, global across blocks with data flow analysis, loop), all at compiler level (TAC).

`TECHNIQUES` maps every pipeline pass to how the report names and classifies it.
`OPT_ONLY` maps the names accepted by `--opt-only` to pipeline passes (`cse` covers the
local, DAG-based one and the global one). Register allocation and peephole rules are
target-level and appear only in the classification table.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Technique:
    pass_name: str        # the name in pipeline.PASSES
    title: str            # the lecture's name
    category: str
    machine: str          # "independent" or "dependent"
    scope: str
    where: str = "TAC"


TECHNIQUES: list[Technique] = [
    Technique("flow of control: jump over jump", "Flow of control: jump over jump",
              "structure-preserving", "independent", "local"),
    Technique("constant folding", "Constant folding", "function-preserving", "independent",
              "local"),
    Technique("constant propagation", "Constant propagation", "function-preserving",
              "independent", "global (data flow)"),
    Technique("copy propagation", "Copy propagation", "function-preserving", "independent",
              "global (data flow)"),
    Technique("algebraic simplification", "Algebraic simplification",
              "algebraic transformation", "independent", "local"),
    Technique("strength reduction", "Strength reduction (operator)",
              "algebraic transformation", "dependent", "local"),
    Technique("DAG local optimization", "Common subexpression elimination (local, DAG)",
              "function-preserving", "independent", "local"),
    Technique("common subexpression elimination", "Common subexpression elimination (global)",
              "function-preserving", "independent", "global (data flow)"),
    Technique("unreachable code elimination", "Unreachable code elimination",
              "function-preserving", "independent", "global (control flow)"),
    Technique("dead-code elimination", "Dead code elimination", "function-preserving",
              "independent", "global (data flow)"),
    Technique("loop-invariant code motion", "Loop-invariant code motion", "loop optimization",
              "independent", "loop"),
    Technique("strength reduction of induction variables",
              "Strength reduction (induction variables)", "loop optimization", "dependent",
              "loop"),
    Technique("induction variable elimination", "Induction variable elimination",
              "loop optimization", "independent", "loop"),
]

TECHNIQUE_BY_PASS = {t.pass_name: t for t in TECHNIQUES}

# --opt-only names -> pipeline passes. Induction variable detection is an analysis (the
# Step 2 table); `iv` is strength reduction of induction variables, and `ivelim` needs
# the reduced variable `iv` creates, so alone it changes nothing.
OPT_ONLY: dict[str, list[str]] = {
    "flow": ["flow of control: jump over jump"],
    "fold": ["constant folding"],
    "constprop": ["constant propagation"],
    "copyprop": ["copy propagation"],
    "algebraic": ["algebraic simplification"],
    "strength": ["strength reduction"],
    "cse": ["DAG local optimization", "common subexpression elimination"],
    "dce": ["dead-code elimination"],
    "unreachable": ["unreachable code elimination"],
    "licm": ["loop-invariant code motion"],
    "iv": ["strength reduction of induction variables"],
    "ivelim": ["induction variable elimination"],
}

TARGET_ROWS = [
    ("Register allocation", "—", "dependent", "—", "target"),
    ("Peephole (each rule)", "—", "dependent", "peephole window", "target"),
]


def classification(technique: Technique) -> str:
    """`[function-preserving · machine independent · local · compiler level]`."""
    return (f"[{technique.category} · machine {technique.machine} · {technique.scope} · "
            "compiler level]")


def passes_for(names: list[str]) -> set[str]:
    """The pipeline passes of some `--opt-only` names (assumed valid)."""
    chosen: set[str] = set()
    for name in names:
        chosen.update(OPT_ONLY[name])
    return chosen


def unknown_names(names: list[str]) -> list[str]:
    return [name for name in names if name not in OPT_ONLY]


def classification_table() -> list[str]:
    """The table of chapter 6 (markdown)."""
    lines = ["| Technique | Category | Machine | Scope | Where |", "|---|---|---|---|---|"]
    for t in TECHNIQUES:
        lines.append(f"| {t.title} | {t.category} | {t.machine} | {t.scope} | {t.where} |")
    for row in TARGET_ROWS:
        lines.append("| " + " | ".join(row) + " |")
    return lines
