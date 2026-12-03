"""Writes the Voyage grammar in BNF, generated from the PLY parser's productions (`--bnf`).

PDF phase: Phase 1 (formal grammar in Backus-Naur Form).
Concept: context-free grammars and BNF notation (Dragon Book 2.2 and 4.2).

The productions are read from the parser PLY built (`lr.productions`), so the BNF in the
report is the grammar the compiler actually uses. Nonterminals print as `<name>`;
keywords and operators as their quoted text; names and literals as their token class
(`ID`, `INT_LIT`, ...). `--bnf` writes `docs/report/grammar.bnf`, copies it into
`01_language.md` between the BNF markers, and writes PLY's `parser.out` and
`parsetab.py` to `build/`.
"""

from pathlib import Path

from voyage.lexer.tokens import TokenKind, fixed_lexeme
from voyage.parser.grammar import BUILD_DIR, get_parser, write_parser_files

BNF_BEGIN = "<!-- BNF:BEGIN"
BNF_END = "<!-- BNF:END -->"

HEADER = [
    "; Voyage grammar in BNF.",
    "; Generated from the PLY parser by `python voy.py --bnf`; do not edit by hand.",
    "; <name> is a nonterminal, 'text' a keyword or operator, ID/INT_LIT/... a token class.",
    "; <empty> derives the empty string.",
    "; Productions with `error` are PLY's error-recovery rules (resynchronize at '.' or 'end').",
    "; <comparison_chain> and <equality_chain> are error productions: they recognize",
    "; a < b < c and a == b == c only to report error P203 (these operators do not chain).",
    "",
]


def _symbol_text(symbol: str, nonterminals: set[str]) -> str:
    if symbol in nonterminals:
        return f"<{symbol}>"
    if symbol == "error":
        return "error"
    fixed = fixed_lexeme(TokenKind(symbol))
    if fixed is not None:
        return f"'{fixed}'"
    return symbol


def grammar_rules() -> list[tuple[str, list[list[str]]]]:
    """(nonterminal, alternatives) in order of first appearance; each alternative is a
    list of grammar symbols (empty list for an empty production)."""
    productions = get_parser().lr.productions[1:]   # production 0 is S' -> program
    rules: dict[str, list[list[str]]] = {}
    for production in productions:
        rules.setdefault(production.name, []).append(list(production.prod))
    return list(rules.items())


def render_bnf() -> str:
    rules = grammar_rules()
    nonterminals = {name for name, _ in rules}
    width = max(len(name) for name in nonterminals) + 2
    lines = list(HEADER)
    for name, alternatives in rules:
        left = f"<{name}>".ljust(width)
        for index, symbols in enumerate(alternatives):
            if symbols:
                right = " ".join(_symbol_text(symbol, nonterminals) for symbol in symbols)
            else:
                right = "ε"
            if index == 0:
                lines.append(f"{left} ::= {right}")
            else:
                lines.append(f"{' ' * width}   | {right}")
        lines.append("")
    return "\n".join(lines)


def insert_bnf(markdown: str, bnf: str) -> str:
    """Replace whatever is between the BNF markers of a markdown text with `bnf`."""
    lines = markdown.split("\n")
    begin = next((i for i, line in enumerate(lines) if line.startswith(BNF_BEGIN)), None)
    end = next((i for i, line in enumerate(lines) if line.startswith(BNF_END)), None)
    if begin is None or end is None or end < begin:
        raise ValueError("the BNF markers were not found in the chapter")
    block = ["```"] + bnf.rstrip("\n").split("\n") + ["```"]
    return "\n".join(lines[:begin + 1] + block + lines[end:])


def write_bnf_report(report_dir: Path, build_dir: Path = BUILD_DIR) -> list[Path]:
    """Write parser.out, parsetab.py, grammar.bnf and update chapter 1; return the paths."""
    written, _ = write_parser_files(build_dir)
    bnf = render_bnf()
    bnf_path = report_dir / "grammar.bnf"
    bnf_path.write_text(bnf, encoding="utf-8", newline="\n")
    written.append(bnf_path)
    chapter_path = report_dir / "01_language.md"
    chapter = chapter_path.read_text(encoding="utf-8")
    chapter_path.write_text(insert_bnf(chapter, bnf), encoding="utf-8", newline="\n")
    written.append(chapter_path)
    return written
