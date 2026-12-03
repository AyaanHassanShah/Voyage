"""Hand-written recursive-descent parsers for G1 (after left-recursion elimination) and
G2 (after left factoring).

PDF phase: Phase 3 (recursive descent parsing).
Concept: recursive-descent parsing with one procedure per nonterminal and one token of
lookahead (Dragon Book 4.4.1, figure 4.13; predictive parsing 2.4.2).

G1': E -> T E' ; E' -> + T E' | eps ; T -> F T' ; T' -> * F T' | eps ; F -> ( E ) | id
G2': S -> if C then L S' | id = E . ; S' -> end | else L end ; L -> S L | eps ;
     C -> id ; E -> id | num
Each procedure looks at the next token to choose an alternative (the grammars are
LL(1), so one token is enough), calls the procedures of the nonterminals in the body and
matches the terminals. An eps alternative is chosen when the lookahead is in FOLLOW of
the nonterminal. Every call adds a node to the parse tree and a line to the call trace.
"""

from dataclasses import dataclass, field

from voyage.grammar_tool.grammar import END_MARKER, EPSILON


@dataclass
class ParseTree:
    symbol: str
    children: list["ParseTree"] = field(default_factory=list)

    def lines(self, depth: int = 0) -> list[str]:
        result = ["  " * depth + self.symbol]
        for child in self.children:
            result.extend(child.lines(depth + 1))
        return result


class ParseError(Exception):
    pass


class RecursiveDescentParser:
    """Shared machinery: the token list, the lookahead, match() and the call trace."""

    def __init__(self, tokens: list[str]) -> None:
        self.tokens = list(tokens) + [END_MARKER]
        self.position = 0
        self.depth = 0
        self.trace: list[str] = []

    @property
    def lookahead(self) -> str:
        return self.tokens[self.position]

    def enter(self, name: str) -> ParseTree:
        self.trace.append(f"{'  ' * self.depth}{name}()  lookahead {self.lookahead}")
        self.depth += 1
        return ParseTree(name)

    def leave(self) -> None:
        self.depth -= 1

    def match(self, terminal: str, node: ParseTree) -> None:
        if self.lookahead != terminal:
            raise ParseError(f"expected {terminal} but found {self.lookahead} "
                             f"at token {self.position + 1}")
        self.trace.append(f"{'  ' * self.depth}match {terminal}")
        node.children.append(ParseTree(terminal))
        self.position += 1

    def epsilon(self, node: ParseTree) -> None:
        self.trace.append(f"{'  ' * self.depth}{EPSILON}")
        node.children.append(ParseTree(EPSILON))

    def finish(self, tree: ParseTree) -> ParseTree:
        if self.lookahead != END_MARKER:
            raise ParseError(f"unexpected {self.lookahead} after a complete sentence")
        return tree


class ExpressionParser(RecursiveDescentParser):
    """G1 after left-recursion elimination."""

    def parse(self) -> ParseTree:
        return self.finish(self.E())

    def E(self) -> ParseTree:            # E -> T E'
        node = self.enter("E")
        node.children.append(self.T())
        node.children.append(self.E_prime())
        self.leave()
        return node

    def E_prime(self) -> ParseTree:      # E' -> + T E' | eps
        node = self.enter("E'")
        if self.lookahead == "+":
            self.match("+", node)
            node.children.append(self.T())
            node.children.append(self.E_prime())
        else:
            self.epsilon(node)
        self.leave()
        return node

    def T(self) -> ParseTree:            # T -> F T'
        node = self.enter("T")
        node.children.append(self.F())
        node.children.append(self.T_prime())
        self.leave()
        return node

    def T_prime(self) -> ParseTree:      # T' -> * F T' | eps
        node = self.enter("T'")
        if self.lookahead == "*":
            self.match("*", node)
            node.children.append(self.F())
            node.children.append(self.T_prime())
        else:
            self.epsilon(node)
        self.leave()
        return node

    def F(self) -> ParseTree:            # F -> ( E ) | id
        node = self.enter("F")
        if self.lookahead == "(":
            self.match("(", node)
            node.children.append(self.E())
            self.match(")", node)
        elif self.lookahead == "id":
            self.match("id", node)
        else:
            raise ParseError(f"expected ( or id but found {self.lookahead} "
                             f"at token {self.position + 1}")
        self.leave()
        return node


class IfParser(RecursiveDescentParser):
    """G2 after left factoring."""

    def parse(self) -> ParseTree:
        return self.finish(self.S())

    def S(self) -> ParseTree:            # S -> if C then L S' | id = E .
        node = self.enter("S")
        if self.lookahead == "if":
            self.match("if", node)
            node.children.append(self.C())
            self.match("then", node)
            node.children.append(self.L())
            node.children.append(self.S_prime())
        elif self.lookahead == "id":
            self.match("id", node)
            self.match("=", node)
            node.children.append(self.E())
            self.match(".", node)
        else:
            raise ParseError(f"expected if or id but found {self.lookahead} "
                             f"at token {self.position + 1}")
        self.leave()
        return node

    def S_prime(self) -> ParseTree:      # S' -> end | else L end
        node = self.enter("S'")
        if self.lookahead == "else":
            self.match("else", node)
            node.children.append(self.L())
            self.match("end", node)
        else:
            self.match("end", node)
        self.leave()
        return node

    def L(self) -> ParseTree:            # L -> S L | eps   (FOLLOW(L) = {end, else})
        node = self.enter("L")
        if self.lookahead in ("if", "id"):
            node.children.append(self.S())
            node.children.append(self.L())
        else:
            self.epsilon(node)
        self.leave()
        return node

    def C(self) -> ParseTree:            # C -> id
        node = self.enter("C")
        self.match("id", node)
        self.leave()
        return node

    def E(self) -> ParseTree:            # E -> id | num
        node = self.enter("E")
        if self.lookahead == "num":
            self.match("num", node)
        else:
            self.match("id", node)
        self.leave()
        return node


PARSERS = {"G1": ExpressionParser, "G2": IfParser}


def recursive_descent(grammar_name: str, tokens: list[str]) -> tuple[ParseTree | None, list[str], str]:
    """Run the hand-written parser for G1 or G2. Returns (tree or None, call trace,
    error message or "")."""
    parser = PARSERS[grammar_name.upper()](tokens)
    try:
        tree = parser.parse()
    except ParseError as error:
        return None, parser.trace, str(error)
    return tree, parser.trace, ""
