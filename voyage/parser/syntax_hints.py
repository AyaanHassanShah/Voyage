"""Clearer messages for common syntax errors, found from the parser's state at the error.

PDF phase: Phase 3 (syntax error handling).
Concept: error reporting in an LR parser (Dragon Book 4.8.3, 4.9.4): when ACTION has no
entry, the parse stack shows what was being recognized, so the message can name the
likely mistake instead of only the unexpected token. The grammar is not changed.

The parser hands over the symbols of the statement being parsed (everything on the stack
after the last `stmts` or `top_items`), the unexpected token, the token before it, and
whether a '.' would have been accepted. The checks, in order:
  P208  a '.' would fit and the token starts a new line with a new statement: the
        previous statement is missing its '.' (reported at the end of that line);
  P204  `n.`, `a[2].` or `5.`: a name, an array element or a value alone;
  P205  `listen.`, `listen 5.`, `listen n + 1.`: nothing, or not a variable, to read into;
  P206  `beam ,`: a broken value right after `beam` (`beam.` itself is legal);
  P207  `int.`: a declaration without a name.
Anything else keeps the general message (P201).
"""

from dataclasses import dataclass

from voyage.lexer.tokens import Token, TokenKind
from voyage.parser import ast

LITERALS = {TokenKind.INT_LIT, TokenKind.REAL_LIT, TokenKind.STR_LIT, TokenKind.CHR_LIT,
            TokenKind.ON, TokenKind.OFF}
TYPES = {"INT", "REAL", "CHR", "STR", "BIT", "type_name"}
# Tokens that begin a statement, or end the block the statement was in.
STATEMENT_STARTS = {TokenKind.ID, TokenKind.BEAM, TokenKind.LISTEN, TokenKind.IF,
                    TokenKind.ORBIT, TokenKind.AIM, TokenKind.LAND, TokenKind.EJECT,
                    TokenKind.SKIP, TokenKind.SWAP, TokenKind.INT, TokenKind.REAL,
                    TokenKind.CHR, TokenKind.STR, TokenKind.BIT, TokenKind.END,
                    TokenKind.HALT, TokenKind.ELSE, TokenKind.ELIF}

# Tokens after which a new statement begins.
STATEMENT_ENDS = {TokenKind.DOT, TokenKind.LAUNCH, TokenKind.THEN, TokenKind.ELSE, TokenKind.END}

@dataclass
class Hint:
    code: str
    message: str
    line: int
    col: int


def _lexeme(symbol) -> str:
    """The text of a stack symbol whose value is a token (a terminal or `type_name`)."""
    value = symbol.value
    return value.lexeme if isinstance(value, Token) else ""


def _missing_dot(token: Token, previous: Token | None, dot_expected: bool) -> Hint | None:
    if previous is None or not dot_expected or token.kind not in STATEMENT_STARTS:
        return None
    if token.line <= previous.line:
        return None
    end = previous.col + len(previous.lexeme)
    return Hint("P208", f"missing '.' at the end of the statement on line {previous.line}",
                previous.line, end)


def _alone(types: list[str], partial: list, token: Token, previous: Token | None) -> Hint | None:
    # A literal is refused before the statement list is reduced, so the stack does not
    # show the statement start; the token before it (end of a statement, or a block
    # keyword) does.
    starts = previous is None or previous.kind in STATEMENT_ENDS
    if starts and token.kind in LITERALS:
        return Hint("P204", f"a value alone is not a statement; did you mean "
                            f"'beam {token.lexeme}.' or 'n = {token.lexeme}.'?",
                    token.line, token.col)
    if token.kind is not TokenKind.DOT:
        return None
    # In this state the parser has usually reduced the name to `ref` already (the state
    # is shared with expressions, where a `.` may follow a name), so look at the node.
    node = partial[0].value if types == ["ref"] else None
    if types == ["ID"] or isinstance(node, ast.NameRef):
        name = node.name if node is not None else _lexeme(partial[0])
        return Hint("P204", f"a name alone is not a statement; did you mean '{name} = <value>.' "
                            f"or a declaration like 'int {name}.'?", token.line, token.col)
    if types == ["ID", "LBRACKET", "expr", "RBRACKET"] or isinstance(node, ast.IndexRef):
        name = node.name if node is not None else _lexeme(partial[0])
        return Hint("P204", f"an array element alone is not a statement; did you mean to "
                            f"assign to it, e.g. '{name}[...] = <value>.'?", token.line, token.col)
    return None


def _listen(types: list[str], token: Token) -> Hint | None:
    if not types or types[0] != "LISTEN" or len(types) > 2:
        return None
    if token.kind is TokenKind.DOT and len(types) == 1:
        return Hint("P205", "listen needs a variable to read into, e.g. 'listen n.'",
                    token.line, token.col)
    if token.kind not in (TokenKind.DOT, TokenKind.ID):
        return Hint("P205", "listen can only read into a variable or array element",
                    token.line, token.col)
    return None


def _beam(types: list[str], token: Token) -> Hint | None:
    if types != ["BEAM"]:
        return None
    return Hint("P206", "beam needs a value to print here, e.g. 'beam n.' "
                        "('beam.' alone prints an empty line)", token.line, token.col)


def _declaration(types: list[str], partial: list, token: Token) -> Hint | None:
    if len(types) != 1 or types[0] not in TYPES:
        return None
    if token.kind not in (TokenKind.DOT, TokenKind.ASSIGN) and token.kind not in LITERALS:
        return None
    type_name = _lexeme(partial[0]) or "int"
    return Hint("P207", f"a declaration needs a name, e.g. '{type_name} n.'",
                token.line, token.col)


def syntax_hint(partial: list, token: Token, previous: Token | None,
                dot_expected: bool) -> Hint | None:
    """A clearer message for the error at `token`, or None to keep the general one.
    `partial` holds the parse-stack symbols of the statement being parsed."""
    types = [symbol.type for symbol in partial]
    return (_missing_dot(token, previous, dot_expected)
            or _alone(types, partial, token, previous)
            or _listen(types, token)
            or _beam(types, token)
            or _declaration(types, partial, token))
