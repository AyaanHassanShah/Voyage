"""Adapter between the hand-written scanner and PLY's parser.

PDF phase: Phase 3 (syntax analysis), connecting it to Phase 2.
Concept: the scanner/parser interface: the parser pulls one token at a time
(Dragon Book 3.1, figure 3.1, "getNextToken").

PLY's parser calls `lexer.token()` and expects objects with `type` (the terminal name),
`value`, `lineno` and `lexpos`, and `None` at the end of the input. `TokenStream` wraps
the token list from `voyage.lexer.scanner` in that interface. The PLY token's `value` is
our whole `Token`, so grammar actions can read its value, lexeme, line and column. This
module also turns terminal names into readable text for syntax error messages.
"""

from dataclasses import dataclass

from voyage.lexer.tokens import LITERAL_DESCRIPTIONS, Token, TokenKind, fixed_lexeme

# The terminal PLY uses for the end of the input.
END_MARKER = "$end"


@dataclass
class PlyToken:
    """The shape of token PLY expects. (Not frozen: PLY adds a `lexer` attribute to the
    token it passes to the error function.)"""

    type: str
    value: Token
    lineno: int
    lexpos: int   # PLY wants a position; we give the token's index in the list
    col: int


class TokenStream:
    """Feeds a scanned token list to PLY, one token per `token()` call."""

    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = [token for token in tokens if token.kind is not TokenKind.EOF]
        self._index = 0

    def token(self) -> PlyToken | None:
        if self._index >= len(self._tokens):
            return None   # PLY's signal for end of input
        token = self._tokens[self._index]
        ply_token = PlyToken(token.kind.value, token, token.line, self._index, token.col)
        self._index += 1
        return ply_token


def terminal_spelling(name: str) -> str:
    """How a PLY terminal name is shown to the programmer: 'then', '+', a name, ..."""
    if name == END_MARKER:
        return "end of file"
    kind = TokenKind(name)
    fixed = fixed_lexeme(kind)
    if fixed is not None:
        return f"'{fixed}'"
    return LITERAL_DESCRIPTIONS[kind]


def describe_token(token: Token) -> str:
    """The unexpected token in an error message: name 'x', number 5, '.', ..."""
    if token.kind is TokenKind.ID:
        return f"name '{token.lexeme}'"
    if token.kind in (TokenKind.INT_LIT, TokenKind.REAL_LIT):
        return f"number {token.lexeme}"
    if token.kind is TokenKind.STR_LIT:
        return f"string {token.lexeme}"
    if token.kind is TokenKind.CHR_LIT:
        return f"character {token.lexeme}"
    return f"'{token.lexeme}'"


def describe_expected(terminal_names: list[str], limit: int = 5) -> str | None:
    """'X', 'X or Y', 'X, Y or Z' for a short list of expected terminals; None when
    there are more than `limit` (a long list would not help the reader)."""
    spellings = sorted(terminal_spelling(name) for name in terminal_names if name != "error")
    if not spellings or len(spellings) > limit:
        return None
    if len(spellings) == 1:
        return spellings[0]
    return ", ".join(spellings[:-1]) + " or " + spellings[-1]
