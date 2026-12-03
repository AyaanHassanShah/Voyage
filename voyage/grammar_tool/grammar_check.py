"""Checks a grammar typed as text before the toolkit builds tables from it.

PDF phase: Phase 3 (context-free grammars as the input of every parsing technique).
Concept: well-formed grammars: productions of the form A -> alpha (Dragon Book 4.2.1),
and productive nonterminals, those that derive some string of terminals (the first step
of removing useless symbols, Dragon Book exercise 4.4.7).

The text format is that of `grammar.py`: rules separated by newlines or ';', '|' between
alternatives, `eps` for the empty string. Each problem is reported with the line it is
on and a reason that says how to fix it. A nonterminal that can never finish deriving
(every alternative needs itself again) would make the tables meaningless and some
transformations undefined, so it is an error too. A size limit keeps the canonical LR(1)
construction fast enough for the browser.
"""

from dataclasses import dataclass

from voyage.grammar_tool.grammar import END_MARKER, EPSILON, Grammar, parse_grammar

MAX_PRODUCTIONS = 40


@dataclass(frozen=True)
class GrammarProblem:
    line: int        # 1-based line of the text (0: the grammar as a whole)
    message: str

    def text(self) -> str:
        where = "grammar" if self.line == 0 else f"line {self.line}"
        return f"{where}: {self.message}"


def _rule_problems(number: int, rule: str) -> list[GrammarProblem]:
    head, arrow, right = rule.partition("->")
    if not arrow:
        return [GrammarProblem(number, f"'{rule}' has no '->'; write rules as 'A -> x y | z'")]
    problems = []
    if not head.strip():
        problems.append(GrammarProblem(number, "nothing before '->'; a rule starts with "
                                               "the nonterminal it defines"))
    elif len(head.split()) > 1:
        problems.append(GrammarProblem(number, f"the left side '{head.strip()}' must be a "
                                               "single nonterminal"))
    elif head.strip() in (EPSILON, END_MARKER):
        problems.append(GrammarProblem(number, f"'{head.strip()}' is reserved and cannot be "
                                               "a nonterminal"))
    if "->" in right:
        problems.append(GrammarProblem(number, "a rule has two '->'; put each rule on its "
                                               "own line or separate rules with ';'"))
    for alternative in right.split("|"):
        symbols = alternative.split()
        if not symbols:
            problems.append(GrammarProblem(number, "an empty alternative; write 'eps' for "
                                                   "the empty string"))
        elif EPSILON in symbols and len(symbols) > 1:
            problems.append(GrammarProblem(number, f"'{EPSILON}' must stand alone in an "
                                                   "alternative"))
        if END_MARKER in symbols:
            problems.append(GrammarProblem(number, f"'{END_MARKER}' is reserved for the end "
                                                   "of the input"))
    return problems


def _first_lines(text: str) -> dict[str, int]:
    """The line of the first rule for each head."""
    lines: dict[str, int] = {}
    for number, line in enumerate(text.split("\n"), start=1):
        for rule in line.split(";"):
            head = rule.partition("->")[0].strip()
            if head and head not in lines:
                lines[head] = number
    return lines


def unproductive(grammar: Grammar) -> list[str]:
    """Nonterminals that derive no string of terminals, found as a fixed point: a
    nonterminal is productive once some alternative uses only terminals and productive
    nonterminals."""
    productive: set[str] = set()
    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            if production.head in productive:
                continue
            if all(not grammar.is_nonterminal(s) or s in productive for s in production.body):
                productive.add(production.head)
                changed = True
    return [head for head in grammar.nonterminals if head not in productive]


def check_grammar_text(name: str, text: str) -> tuple[Grammar | None, list[GrammarProblem]]:
    """The grammar, or None and every problem found."""
    problems: list[GrammarProblem] = []
    rule_count = 0
    for number, line in enumerate(text.split("\n"), start=1):
        for rule in line.split(";"):
            if rule.strip():
                rule_count += 1
                problems += _rule_problems(number, rule.strip())
    if rule_count == 0:
        return None, [GrammarProblem(0, "no rules; write at least one, e.g. 'S -> a S | b'")]
    if problems:
        return None, problems
    grammar = parse_grammar(name, text)
    if len(grammar.productions) > MAX_PRODUCTIONS:
        return None, [GrammarProblem(0, f"{len(grammar.productions)} productions; the "
                                        f"interface handles at most {MAX_PRODUCTIONS}")]
    lines = _first_lines(text)
    for head in unproductive(grammar):
        problems.append(GrammarProblem(lines.get(head, 0), f"'{head}' never derives a string "
                                       "of terminals: every alternative needs a nonterminal "
                                       "that cannot finish; add an alternative that can"))
    if problems:
        return None, problems
    return grammar, []
