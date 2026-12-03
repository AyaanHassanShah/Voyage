"""The scanner: turns source text into tokens by driving the DFAs with maximal munch.

PDF phase: Phase 2 (lexical analysis: tokens, keyword recognition, lexical errors).
Concept: simulating a DFA with the longest-match ("maximal munch") rule (Dragon Book
3.8.3), reserved words through a keyword table (3.4.3), panic-mode error recovery (3.1.4).

For each token: skip whitespace, look at the first character to choose a DFA (for '-'
one more character decides between a comment and an operator), then run the DFA,
remembering the last accepting state seen. When the DFA has no move, retract the input
to just after that accepting state and build the token; an identifier is then looked up
in the keyword table. A malformed lexeme is reported, skipped, and scanning continues,
so one run reports every lexical error.
"""

import io

from voyage.diagnostics import DiagnosticBag
from voyage.lexer.buffer import DEFAULT_HALF_SIZE, EOF, TwoBufferInput
from voyage.lexer.dfa import (
    CHARACTER_DFA, COMMENT_DFA, DFA, DIGITS, IDENTIFIER_DFA, LETTERS, NUMBER_DFA,
    OPERATOR_CHARS, OPERATOR_DFA, STRING_DFA,
)
from voyage.lexer.tokens import KEYWORDS, Token, TokenKind

WHITESPACE = frozenset(" \t\r\n")
STRING_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", "'": "'"}
CHAR_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", "`": "`"}


def decode_escapes(body: str, escapes: dict[str, str]) -> str:
    """Replace each escape sequence in a literal's body by the character it stands for.
    Only called on lexemes the DFA accepted, so every escape is valid."""
    result: list[str] = []
    index = 0
    while index < len(body):
        char = body[index]
        if char == "\\" and index + 1 < len(body):
            result.append(escapes[body[index + 1]])
            index += 2
        else:
            result.append(char)
            index += 1
    return "".join(result)


def find_bad_escape(lexeme: str, escapes: dict[str, str]) -> int:
    """Offset of the backslash of the first invalid escape in a literal, or -1."""
    index = 1   # skip the opening quote or backtick
    while index < len(lexeme) - 1:
        if lexeme[index] == "\\":
            if lexeme[index + 1] in escapes:
                index += 2
                continue
            return index
        index += 1
    return -1


def token_value(kind: TokenKind, lexeme: str) -> int | float | str | bool | None:
    """The attribute value of a token, computed from its lexeme."""
    if kind is TokenKind.INT_LIT:
        return int(lexeme)
    if kind is TokenKind.REAL_LIT:
        return float(lexeme)
    if kind is TokenKind.STR_LIT:
        return decode_escapes(lexeme[1:-1], STRING_ESCAPES)
    if kind is TokenKind.CHR_LIT:
        return decode_escapes(lexeme[1:-1], CHAR_ESCAPES)
    if kind is TokenKind.ON:
        return True
    if kind is TokenKind.OFF:
        return False
    if kind is TokenKind.ID:
        return lexeme
    return None


def unknown_character_message(char: str) -> str:
    if char.isprintable():
        shown = f"'{char}'"
    else:
        shown = f"U+{ord(char):04X}"
    message = f"unknown character {shown}"
    if char == "!":
        message += " (write '!=' for not-equal, or 'not' for negation)"
    return message


class Scanner:
    """Produces the tokens of one source text, reporting lexical errors into a bag."""

    def __init__(self, source: str, diagnostics: DiagnosticBag,
                 half_size: int = DEFAULT_HALF_SIZE) -> None:
        # newline=None turns "\r\n" into "\n", so Windows files scan like Unix files.
        self._input = TwoBufferInput(io.StringIO(source, newline=None), half_size)
        self._diagnostics = diagnostics

    def scan_all(self) -> list[Token]:
        """Every token up to and including the EOF token."""
        tokens: list[Token] = []
        while True:
            token = self.next_token()
            tokens.append(token)
            if token.kind is TokenKind.EOF:
                return tokens

    def next_token(self) -> Token:
        """The next real token; whitespace, comments and bad lexemes are skipped."""
        while True:
            self._input.start_lexeme()
            char = self._input.next_char()
            if char == EOF:
                line, col = self._input.lexeme_start()
                return Token(TokenKind.EOF, "", None, line, col)
            if char in WHITESPACE:
                continue
            dfa = self._choose_dfa(char)
            if dfa is None:
                line, col = self._input.lexeme_start()
                self._diagnostics.error("L101", unknown_character_message(char), line, col)
                continue   # recovery: drop the character and go on
            self._input.retract()   # the chosen DFA reads the first character itself
            token = self._run_dfa(dfa)
            if token is not None:
                return token

    def _choose_dfa(self, first: str) -> DFA | None:
        """Pick the DFA from the first character, like the start state of one big DFA."""
        if first in LETTERS or first == "_":
            return IDENTIFIER_DFA
        if first in DIGITS:
            return NUMBER_DFA
        if first == "'":
            return STRING_DFA
        if first == "`":
            return CHARACTER_DFA
        if first == "-":
            # One character of lookahead: "--" starts a comment, "-" or "-=" an operator.
            following = self._input.next_char()
            self._input.retract()
            if following == "-":
                return COMMENT_DFA
            return OPERATOR_DFA
        if first in OPERATOR_CHARS:
            return OPERATOR_DFA
        return None

    def _run_dfa(self, dfa: DFA) -> Token | None:
        """Maximal munch: run until the DFA has no move, then back up to the last final
        state. Returns a token, or None for a comment or an erroneous lexeme."""
        state = dfa.start
        chars_read = 0
        last_final_state: int | None = None
        last_final_length = 0
        while True:
            char = self._input.next_char()
            chars_read += 1
            next_state = dfa.move(state, char)
            if next_state is None:
                break
            state = next_state
            if dfa.is_final(state):
                last_final_state = state
                last_final_length = chars_read
        if last_final_state is not None:
            # Give back everything read after the last final state (e.g. ".x" in "5.x").
            for _ in range(chars_read - last_final_length):
                self._input.retract()
            return self._accept(dfa, last_final_state)
        # The DFA never reached a final state: give back the character it stopped on
        # (often the newline) and report why it got stuck.
        self._input.retract()
        code = dfa.stuck_errors.get(state)
        if code is None:
            raise RuntimeError(f"scanner bug: {dfa.name} DFA stuck in state {state}")
        self._report(code)
        return None

    def _accept(self, dfa: DFA, state: int) -> Token | None:
        if state in dfa.error_accepting:
            self._report(dfa.error_accepting[state])
            return None
        kind = dfa.accepting[state]
        if kind is TokenKind.COMMENT:
            return None
        lexeme = self._input.lexeme()
        if kind is TokenKind.ID:
            # Keyword recognition: the identifier DFA accepts every name; the table decides.
            kind = KEYWORDS.get(lexeme, TokenKind.ID)
        line, col = self._input.lexeme_start()
        return Token(kind, lexeme, token_value(kind, lexeme), line, col)

    def _report(self, code: str) -> None:
        """Report a lexical error for the current lexeme (which is then skipped)."""
        lexeme = self._input.lexeme()
        line, col = self._input.lexeme_start()
        if code == "L101":
            message = unknown_character_message(lexeme[0])
        elif code == "L102":
            message = "unterminated string: add the closing ' before the end of the line"
        elif code == "L103":
            message = ("unterminated character literal: add the closing ` "
                       "before the end of the line")
        elif code == "L104":
            message = "empty character literal: put exactly one character between the backticks"
        elif code == "L105":
            message = (f"character literal {lexeme} has more than one character; "
                       "use a string in single quotes for text")
        elif code == "L106":
            if lexeme.startswith("'"):
                escapes, where, valid = STRING_ESCAPES, "a string", "\\n \\t \\\\ \\'"
            else:
                escapes, where, valid = CHAR_ESCAPES, "a character literal", "\\n \\t \\\\ \\`"
            offset = find_bad_escape(lexeme, escapes)
            col += offset   # point at the backslash (literals never span lines)
            bad = lexeme[offset + 1]
            message = f"unknown escape sequence '\\{bad}' in {where} (valid: {valid})"
        elif code == "L107":
            message = f"malformed number '{lexeme}': a name cannot start with a digit"
        else:
            raise ValueError(f"scanner bug: no message for {code}")
        self._diagnostics.error(code, message, line, col)


def scan(source: str, diagnostics: DiagnosticBag,
         half_size: int = DEFAULT_HALF_SIZE) -> list[Token]:
    """Scan a whole program. Errors go into `diagnostics`; the token list ends with EOF."""
    return Scanner(source, diagnostics, half_size).scan_all()


def format_token_table(tokens: list[Token]) -> list[str]:
    """The `--tokens` table: kind, lexeme, line and column, in aligned columns."""
    header = ("KIND", "LEXEME", "LINE", "COL")
    rows = [header]
    for token in tokens:
        lexeme = token.lexeme
        if token.kind is TokenKind.EOF:
            lexeme = "(end of input)"
        rows.append((token.kind.value, lexeme, str(token.line), str(token.col)))
    kind_width = max(len(row[0]) for row in rows)
    lexeme_width = max(len(row[1]) for row in rows)
    line_width = max(len(row[2]) for row in rows)
    col_width = max(len(row[3]) for row in rows)
    return [
        f"{kind:<{kind_width}}  {lexeme:<{lexeme_width}}  {line:>{line_width}}  {col:>{col_width}}"
        for kind, lexeme, line, col in rows
    ]
