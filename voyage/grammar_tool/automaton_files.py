"""Writes the LR automaton pictures: `docs/report/automata/NAME_METHOD.{mmd,svg,dot}`.

PDF phase: Phase 3 (LR item-set automata as report material).
Concept: none of its own; it calls `automaton.py` (data, Mermaid, DOT) and
`automaton_svg.py` (the drawing) for each demo grammar and LR method.

`python voy.py --automaton NAME --method M` writes one grammar's files (all four LR
methods when no method is given); `--report` writes every grammar and method. Chapter 3
embeds some of the Mermaid diagrams through `mermaid_block`. The .dot file is only for
readers who have Graphviz; nothing in Voyage runs it.
"""

from pathlib import Path

from voyage.grammar_tool.automaton import (
    AUTOMATON_METHODS, Automaton, build_automaton, dot_text, mermaid_text,
)
from voyage.grammar_tool.automaton_svg import automaton_svg
from voyage.grammar_tool.grammars import GRAMMAR_NAMES, get_grammar

AUTOMATA_DIR = "automata"


def automaton_for(name: str, method: str) -> Automaton:
    """The automaton of demo grammar `name` (G1..G5, VOY) for one LR method."""
    return build_automaton(get_grammar(name), method)


def write_automaton(name: str, method: str, out_dir: Path) -> list[Path]:
    """Write NAME_METHOD.mmd, .svg and .dot into `out_dir`; return the paths."""
    automaton = automaton_for(name, method)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{name.upper()}_{method}"
    contents = [(".mmd", mermaid_text(automaton)), (".svg", automaton_svg(automaton)),
                (".dot", dot_text(automaton))]
    written = []
    for suffix, text in contents:
        path = out_dir / (stem + suffix)
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written


def write_grammar_automata(name: str, methods: list[str], report_dir: Path) -> list[Path]:
    written: list[Path] = []
    for method in methods:
        written += write_automaton(name, method, report_dir / AUTOMATA_DIR)
    return written


def write_all_automata(report_dir: Path) -> list[Path]:
    """Every demo grammar with every LR method (used by --report)."""
    written: list[Path] = []
    for name in GRAMMAR_NAMES:
        written += write_grammar_automata(name, AUTOMATON_METHODS, report_dir)
    return written


def mermaid_block(name: str, method: str) -> list[str]:
    """A fenced ```mermaid block for a markdown chapter."""
    text = mermaid_text(automaton_for(name, method))
    return ["```mermaid"] + text.rstrip("\n").split("\n") + ["```"]
