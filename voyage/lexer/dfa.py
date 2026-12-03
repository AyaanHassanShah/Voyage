"""Explicit DFA transition tables, one per token class.

PDF phase: Phase 2 (lexical analysis: finite state machines for token recognition).
Concept: deterministic finite automata given as transition tables, state x input class ->
state (Dragon Book 3.6.4 and 3.8.3, "transition diagrams" in 3.4).

Characters are first mapped to a small set of character classes (letter, digit, quote,
...), so each table has a handful of columns instead of one per character. A missing
entry means "no move": the DFA stops. Accepting states map to a token kind. Some states
accept a malformed lexeme on purpose ("error-accepting", e.g. `12abc`) so the scanner can
skip all of it, and `stuck_errors` says which error to report when the DFA stops in a
non-accepting state (e.g. a string still open at the end of the line).
"""

import string
from dataclasses import dataclass
from typing import Callable

from voyage.lexer.buffer import EOF
from voyage.lexer.tokens import TokenKind

LETTERS = frozenset(string.ascii_letters)
DIGITS = frozenset(string.digits)


@dataclass(frozen=True)
class DFA:
    name: str                           # short name, also the .dot file name
    title: str                          # heading in the report
    regex: str                          # the regular expression this DFA recognizes
    classes: list[str]                  # character classes, in table column order
    class_descriptions: dict[str, str]  # class -> which characters belong to it
    classify: Callable[[str], str]      # character -> class
    start: int
    state_names: dict[int, str]         # every state, with a short description
    transitions: dict[tuple[int, str], int]
    accepting: dict[int, TokenKind]     # state -> token kind
    error_accepting: dict[int, str]     # state -> error code (lexeme accepted, then reported)
    stuck_errors: dict[int, str]        # state -> error code when the DFA stops there

    def move(self, state: int, char: str) -> int | None:
        """The next state, or None when the table has no entry (the DFA stops)."""
        return self.transitions.get((state, self.classify(char)))

    def is_final(self, state: int) -> bool:
        return state in self.accepting or state in self.error_accepting

    def states(self) -> list[int]:
        return sorted(self.state_names)


def _table(rows: list[tuple[int, list[str], int]]) -> dict[tuple[int, str], int]:
    """Build a transition table from rows (from_state, classes, to_state). Refuses two
    entries for the same (state, class), which would make the automaton nondeterministic."""
    table: dict[tuple[int, str], int] = {}
    for source, classes, target in rows:
        for char_class in classes:
            key = (source, char_class)
            if key in table:
                raise ValueError(f"two moves for state {source} on {char_class}: not a DFA")
            table[key] = target
    return table


def _is_line_end(char: str) -> bool:
    return char == EOF or char == "\n"


# --- identifiers and keywords ---------------------------------------------------------

def _classify_identifier(char: str) -> str:
    if char in LETTERS:
        return "letter"
    if char in DIGITS:
        return "digit"
    if char == "_":
        return "underscore"
    return "other"


IDENTIFIER_DFA = DFA(
    name="identifier",
    title="Identifiers and keywords",
    regex="[A-Za-z_][A-Za-z0-9_]*",
    classes=["letter", "digit", "underscore", "other"],
    class_descriptions={
        "letter": "A-Z and a-z",
        "digit": "0-9",
        "underscore": "the underscore _",
        "other": "any other character, or end of input",
    },
    classify=_classify_identifier,
    start=0,
    state_names={0: "start", 1: "inside a name"},
    transitions=_table([
        (0, ["letter", "underscore"], 1),
        (1, ["letter", "digit", "underscore"], 1),
    ]),
    accepting={1: TokenKind.ID},   # the scanner then looks the lexeme up in KEYWORDS
    error_accepting={},
    stuck_errors={},
)


# --- integer and real numbers ---------------------------------------------------------

def _classify_number(char: str) -> str:
    if char in DIGITS:
        return "digit"
    if char == ".":
        return "dot"
    if char in LETTERS or char == "_":
        return "letter"
    return "other"


NUMBER_DFA = DFA(
    name="number",
    title="Integer and real numbers",
    regex="[0-9]+ (int)  |  [0-9]+\\.[0-9]+ (real)",
    classes=["digit", "dot", "letter", "other"],
    class_descriptions={
        "digit": "0-9",
        "dot": "the period .",
        "letter": "A-Z, a-z and _",
        "other": "any other character, or end of input",
    },
    classify=_classify_number,
    start=0,
    state_names={
        0: "start",
        1: "digits (an int)",
        2: "digits and a dot",
        3: "digits, dot, digits (a real)",
        4: "a number running into letters",
    },
    transitions=_table([
        (0, ["digit"], 1),
        (1, ["digit"], 1),
        (1, ["dot"], 2),
        (2, ["digit"], 3),
        (3, ["digit"], 3),
        (1, ["letter"], 4),
        (3, ["letter"], 4),
        (4, ["letter", "digit"], 4),
    ]),
    # State 2 is not accepting: in "5.x" the DFA stops in state 2, so the scanner falls
    # back to the last accepting state (1, the int 5) and retracts the dot.
    accepting={1: TokenKind.INT_LIT, 3: TokenKind.REAL_LIT},
    error_accepting={4: "L107"},
    stuck_errors={},
)


# --- string literals ------------------------------------------------------------------

def _classify_string(char: str) -> str:
    if _is_line_end(char):
        return "line_end"
    if char == "'":
        return "quote"
    if char == "\\":
        return "backslash"
    if char == "n" or char == "t":
        return "escape_letter"
    return "other"


STRING_DFA = DFA(
    name="string",
    title="String literals",
    regex="'([^'\\\\\\n]|\\\\[nt\\\\'])*'",
    classes=["quote", "backslash", "escape_letter", "line_end", "other"],
    class_descriptions={
        "quote": "the single quote '",
        "backslash": "the backslash \\",
        "escape_letter": "the letters n and t",
        "line_end": "newline, or end of input",
        "other": "any other character",
    },
    classify=_classify_string,
    start=0,
    state_names={
        0: "start",
        1: "inside the string",
        2: "after a backslash",
        3: "closed string",
        4: "inside, after a bad escape",
        5: "after a backslash, after a bad escape",
        6: "closed string with a bad escape",
    },
    transitions=_table([
        (0, ["quote"], 1),
        (1, ["quote"], 3),
        (1, ["backslash"], 2),
        (1, ["escape_letter", "other"], 1),
        (2, ["quote", "backslash", "escape_letter"], 1),   # \' \\ \n \t
        (2, ["other"], 4),                                 # e.g. \q
        (4, ["quote"], 6),
        (4, ["backslash"], 5),
        (4, ["escape_letter", "other"], 4),
        (5, ["quote", "backslash", "escape_letter", "other"], 4),
    ]),
    accepting={3: TokenKind.STR_LIT},
    error_accepting={6: "L106"},
    stuck_errors={1: "L102", 2: "L102", 4: "L102", 5: "L102"},
)


# --- character literals ---------------------------------------------------------------

def _classify_character(char: str) -> str:
    if _is_line_end(char):
        return "line_end"
    if char == "`":
        return "backtick"
    if char == "\\":
        return "backslash"
    if char == "n" or char == "t":
        return "escape_letter"
    return "other"


CHARACTER_DFA = DFA(
    name="character",
    title="Character literals",
    regex="`([^`\\\\\\n]|\\\\[nt\\\\`])`",
    classes=["backtick", "backslash", "escape_letter", "line_end", "other"],
    class_descriptions={
        "backtick": "the backtick",
        "backslash": "the backslash \\",
        "escape_letter": "the letters n and t",
        "line_end": "newline, or end of input",
        "other": "any other character",
    },
    classify=_classify_character,
    start=0,
    state_names={
        0: "start",
        1: "after the opening backtick",
        2: "after a backslash",
        3: "one character read",
        4: "closed literal",
        5: "more than one character read",
        6: "closed literal with several characters",
        7: "closed empty literal",
        8: "after a bad escape",
        9: "closed literal with a bad escape",
        10: "after a backslash, several characters read",
    },
    transitions=_table([
        (0, ["backtick"], 1),
        (1, ["backtick"], 7),
        (1, ["backslash"], 2),
        (1, ["escape_letter", "other"], 3),
        (2, ["backtick", "backslash", "escape_letter"], 3),   # \` \\ \n \t
        (2, ["other"], 8),                                    # e.g. \q
        (3, ["backtick"], 4),
        (3, ["backslash"], 10),
        (3, ["escape_letter", "other"], 5),
        (5, ["backtick"], 6),
        (5, ["backslash"], 10),
        (5, ["escape_letter", "other"], 5),
        (10, ["backtick", "backslash", "escape_letter", "other"], 5),
        (8, ["backtick"], 9),
        (8, ["backslash", "escape_letter", "other"], 8),
    ]),
    accepting={4: TokenKind.CHR_LIT},
    error_accepting={6: "L105", 7: "L104", 9: "L106"},
    stuck_errors={1: "L103", 2: "L103", 3: "L103", 5: "L103", 8: "L103", 10: "L103"},
)


# --- comments -------------------------------------------------------------------------

def _classify_comment(char: str) -> str:
    if _is_line_end(char):
        return "line_end"
    if char == "-":
        return "minus"
    return "other"


COMMENT_DFA = DFA(
    name="comment",
    title="Comments",
    regex="--[^\\n]*",
    classes=["minus", "line_end", "other"],
    class_descriptions={
        "minus": "the minus sign -",
        "line_end": "newline, or end of input",
        "other": "any other character",
    },
    classify=_classify_comment,
    start=0,
    state_names={0: "start", 1: "one minus", 2: "inside the comment"},
    transitions=_table([
        (0, ["minus"], 1),
        (1, ["minus"], 2),
        (2, ["minus", "other"], 2),
    ]),
    # The scanner only starts this DFA when it has seen "--", so state 1 never gets stuck.
    accepting={2: TokenKind.COMMENT},
    error_accepting={},
    stuck_errors={},
)


# --- operators and separators ---------------------------------------------------------

# (character, class name, token for the character alone, token when followed by '=')
_OPERATOR_ROWS: list[tuple[str, str, TokenKind | None, TokenKind | None]] = [
    ("+", "plus", TokenKind.PLUS, TokenKind.PLUSEQ),
    ("-", "minus", TokenKind.MINUS, TokenKind.MINUSEQ),
    ("*", "star", TokenKind.STAR, TokenKind.STAREQ),
    ("/", "slash", TokenKind.SLASH, TokenKind.SLASHEQ),
    ("%", "percent", TokenKind.PERCENT, TokenKind.PERCENTEQ),
    ("=", "equals", TokenKind.ASSIGN, TokenKind.EQ),
    ("<", "less", TokenKind.LT, TokenKind.LE),
    (">", "greater", TokenKind.GT, TokenKind.GE),
    ("!", "bang", None, TokenKind.NE),     # '!' alone is not a Voyage token
    (".", "dot", TokenKind.DOT, None),
    (",", "comma", TokenKind.COMMA, None),
    ("(", "lparen", TokenKind.LPAREN, None),
    (")", "rparen", TokenKind.RPAREN, None),
    ("[", "lbracket", TokenKind.LBRACKET, None),
    ("]", "rbracket", TokenKind.RBRACKET, None),
]

OPERATOR_CHARS = frozenset(row[0] for row in _OPERATOR_ROWS)
_OPERATOR_CLASS = {row[0]: row[1] for row in _OPERATOR_ROWS}


def _classify_operator(char: str) -> str:
    return _OPERATOR_CLASS.get(char, "other")


def _build_operator_dfa() -> DFA:
    """Every operator is at most two characters, and the second one is always '='.
    So the DFA is a fan of one state per first character, each with an optional
    '=' move to a second state. States are numbered in the order of _OPERATOR_ROWS."""
    state_names = {0: "start"}
    rows: list[tuple[int, list[str], int]] = []
    accepting: dict[int, TokenKind] = {}
    stuck_errors: dict[int, str] = {}
    next_state = 1
    for char, char_class, single_kind, with_equals_kind in _OPERATOR_ROWS:
        first = next_state
        next_state += 1
        rows.append((0, [char_class], first))
        state_names[first] = f"read {char}"
        if single_kind is None:
            stuck_errors[first] = "L101"
        else:
            accepting[first] = single_kind
        if with_equals_kind is not None:
            second = next_state
            next_state += 1
            rows.append((first, ["equals"], second))
            state_names[second] = f"read {char}="
            accepting[second] = with_equals_kind
    classes = [row[1] for row in _OPERATOR_ROWS] + ["other"]
    descriptions = {row[1]: f"the character {row[0]}" for row in _OPERATOR_ROWS}
    descriptions["other"] = "any other character, or end of input"
    return DFA(
        name="operator",
        title="Operators and separators",
        regex="\\+=? | -=? | \\*=? | /=? | %=? | ==? | <=? | >=? | != | \\. | , | \\( | \\) | \\[ | \\]",
        classes=classes,
        class_descriptions=descriptions,
        classify=_classify_operator,
        start=0,
        state_names=state_names,
        transitions=_table(rows),
        accepting=accepting,
        error_accepting={},
        stuck_errors=stuck_errors,
    )


OPERATOR_DFA = _build_operator_dfa()

# Every DFA, in the order the report shows them.
ALL_DFAS: list[DFA] = [
    IDENTIFIER_DFA, NUMBER_DFA, STRING_DFA, CHARACTER_DFA, COMMENT_DFA, OPERATOR_DFA,
]
