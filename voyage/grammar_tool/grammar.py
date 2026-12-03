"""A small context-free grammar model for the parsing-technique demonstrations.

PDF phase: Phase 3 (syntax analysis demonstrations).
Concept: context-free grammars: terminals, nonterminals, productions, start symbol
(Dragon Book 4.2.1), and the augmented grammar used by LR parsers (4.6.2).

Grammars are written as text, one rule per line or separated by ';', with '|' between
alternatives and `eps` for the empty string:  `E -> E + T | T ; T -> id`.
Symbols are separated by spaces. A symbol is a nonterminal exactly when it appears on
the left of some rule; every other symbol is a terminal. The first rule's head is the
start symbol. Symbol lists keep the order in which symbols first appear, so every
table printed from a grammar has a stable, textbook-like row and column order.
"""

from dataclasses import dataclass, field

EPSILON = "eps"
END_MARKER = "$"


@dataclass(frozen=True)
class Production:
    head: str
    body: tuple[str, ...]   # an empty tuple is the empty production A -> eps

    def __str__(self) -> str:
        if not self.body:
            return f"{self.head} -> {EPSILON}"
        return f"{self.head} -> {' '.join(self.body)}"


@dataclass
class Grammar:
    name: str
    productions: list[Production]
    start: str
    nonterminals: list[str] = field(init=False)
    terminals: list[str] = field(init=False)

    def __post_init__(self) -> None:
        self.nonterminals = []
        for production in self.productions:
            if production.head not in self.nonterminals:
                self.nonterminals.append(production.head)
        nonterminal_set = set(self.nonterminals)
        self.terminals = []
        for production in self.productions:
            for symbol in production.body:
                if symbol not in nonterminal_set and symbol not in self.terminals:
                    self.terminals.append(symbol)
        self._nonterminal_set = nonterminal_set
        # A rank for every symbol: terminals in order, then $, then nonterminals, then
        # eps. Used to print sets in a stable order (computed once; it is used a lot).
        ranked = list(self.terminals) + [END_MARKER] + list(self.nonterminals) + [EPSILON]
        self._order = {symbol: index for index, symbol in enumerate(ranked)}

    def is_nonterminal(self, symbol: str) -> bool:
        return symbol in self._nonterminal_set

    def alternatives(self, head: str) -> list[Production]:
        return [p for p in self.productions if p.head == head]

    def production_index(self, production: Production) -> int:
        return self.productions.index(production)

    def to_lines(self) -> list[str]:
        """One line per nonterminal: `E -> E + T | T`."""
        lines = []
        for head in self.nonterminals:
            bodies = [" ".join(p.body) if p.body else EPSILON for p in self.alternatives(head)]
            lines.append(f"{head} -> {' | '.join(bodies)}")
        return lines

    def augmented(self) -> "Grammar":
        """The augmented grammar: a new start symbol S' with production 0 = S' -> S, so
        an LR parser accepts exactly when it reduces by production 0 (Dragon Book 4.6.2)."""
        new_start = fresh_name(self.start, self.nonterminals + self.terminals)
        productions = [Production(new_start, (self.start,))] + list(self.productions)
        return Grammar(self.name, productions, new_start)

    def sorted_symbols(self, symbols: set[str]) -> list[str]:
        """The symbols in grammar order (terminals, $, nonterminals, eps)."""
        last = len(self._order)
        return sorted(symbols, key=lambda symbol: (self._order.get(symbol, last), symbol))


def fresh_name(base: str, taken: list[str]) -> str:
    """`base'`, or `base''` if that is taken, and so on."""
    name = base + "'"
    while name in taken:
        name += "'"
    return name


def parse_grammar(name: str, text: str) -> Grammar:
    """Read a grammar from the text format described in the module docstring."""
    productions: list[Production] = []
    for line in text.split("\n"):
        for rule in line.split(";"):
            rule = rule.strip()
            if not rule:
                continue
            head, arrow, right = rule.partition("->")
            if not arrow or not head.strip():
                raise ValueError(f"grammar {name}: rule {rule!r} needs the form 'A -> ...'")
            for alternative in right.split("|"):
                symbols = alternative.split()
                if symbols == [EPSILON]:
                    symbols = []
                productions.append(Production(head.strip(), tuple(symbols)))
    if not productions:
        raise ValueError(f"grammar {name} has no rules")
    return Grammar(name, productions, productions[0].head)


def grammar_from_rules(name: str, order: list[str], rules: dict[str, list[tuple[str, ...]]],
                       start: str) -> Grammar:
    """Build a grammar from bodies grouped by head (used by the transformations)."""
    productions = [Production(head, body) for head in order for body in rules[head]]
    return Grammar(name, productions, start)
