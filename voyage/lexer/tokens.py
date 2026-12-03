"""Token kinds, the keyword table and the Token record.

PDF phase: Phase 2 (lexical analysis: tokens, lexemes and keyword recognition).
Concept: tokens, patterns and lexemes (Dragon Book 3.1.2); reserved words handled by a
keyword table looked up after the identifier DFA accepts (Dragon Book 3.4.3).

A token is a pair (kind, attribute): `kind` is what the parser sees, `value` is the
attribute (the number, the decoded string, the name). The token kind names are also the
terminal names of the PLY grammar. Keywords are not separate DFAs: the identifier DFA
accepts any name and the scanner then looks the lexeme up in KEYWORDS.
"""

from dataclasses import dataclass
from enum import Enum


class TokenKind(Enum):
    # Names and literals
    ID = "ID"
    INT_LIT = "INT_LIT"
    REAL_LIT = "REAL_LIT"
    STR_LIT = "STR_LIT"
    CHR_LIT = "CHR_LIT"

    # Keywords (35), one kind per keyword, named by the keyword in capitals
    LAUNCH = "LAUNCH"
    HALT = "HALT"
    MISSION = "MISSION"
    LAND = "LAND"
    IF = "IF"
    THEN = "THEN"
    ELIF = "ELIF"
    ELSE = "ELSE"
    END = "END"
    ORBIT = "ORBIT"
    FROM = "FROM"
    TO = "TO"
    BY = "BY"
    WHILE = "WHILE"
    AGAIN = "AGAIN"
    TIMES = "TIMES"
    EJECT = "EJECT"
    SKIP = "SKIP"
    AIM = "AIM"
    HIT = "HIT"
    MISS = "MISS"
    BEAM = "BEAM"
    LISTEN = "LISTEN"
    AND = "AND"
    OR = "OR"
    NOT = "NOT"
    IN = "IN"
    ON = "ON"
    OFF = "OFF"
    INT = "INT"
    REAL = "REAL"
    CHR = "CHR"
    STR = "STR"
    BIT = "BIT"
    SWAP = "SWAP"

    # Operators
    PLUS = "PLUS"            # +
    MINUS = "MINUS"          # -
    STAR = "STAR"            # *
    SLASH = "SLASH"          # /
    PERCENT = "PERCENT"      # %
    ASSIGN = "ASSIGN"        # =
    PLUSEQ = "PLUSEQ"        # +=
    MINUSEQ = "MINUSEQ"      # -=
    STAREQ = "STAREQ"        # *=
    SLASHEQ = "SLASHEQ"      # /=
    PERCENTEQ = "PERCENTEQ"  # %=
    EQ = "EQ"                # ==
    NE = "NE"                # !=
    LT = "LT"                # <
    LE = "LE"                # <=
    GT = "GT"                # >
    GE = "GE"                # >=

    # Separators and the statement terminator
    DOT = "DOT"              # .
    COMMA = "COMMA"          # ,
    LPAREN = "LPAREN"        # (
    RPAREN = "RPAREN"        # )
    LBRACKET = "LBRACKET"    # [
    RBRACKET = "RBRACKET"    # ]

    # Internal kinds: a comment is accepted by its DFA and then dropped; EOF ends the list.
    COMMENT = "COMMENT"
    EOF = "EOF"


# The 35 reserved words of SPEC section 3, in the order of its keyword table.
KEYWORD_LIST: list[str] = [
    "launch", "halt", "mission", "land",
    "if", "then", "elif", "else", "end",
    "orbit", "from", "to", "by", "while", "again", "times", "eject", "skip",
    "aim", "hit", "miss",
    "beam", "listen",
    "and", "or", "not", "in",
    "on", "off",
    "int", "real", "chr", "str", "bit",
    "swap",
]

# Keyword table: lexeme -> token kind. Every keyword's kind has the keyword's name in capitals.
KEYWORDS: dict[str, TokenKind] = {word: TokenKind[word.upper()] for word in KEYWORD_LIST}

# The fixed text of every operator and separator kind.
SYMBOL_LEXEMES: dict[TokenKind, str] = {
    TokenKind.PLUS: "+", TokenKind.MINUS: "-", TokenKind.STAR: "*",
    TokenKind.SLASH: "/", TokenKind.PERCENT: "%", TokenKind.ASSIGN: "=",
    TokenKind.PLUSEQ: "+=", TokenKind.MINUSEQ: "-=", TokenKind.STAREQ: "*=",
    TokenKind.SLASHEQ: "/=", TokenKind.PERCENTEQ: "%=", TokenKind.EQ: "==",
    TokenKind.NE: "!=", TokenKind.LT: "<", TokenKind.LE: "<=", TokenKind.GT: ">",
    TokenKind.GE: ">=", TokenKind.DOT: ".", TokenKind.COMMA: ",",
    TokenKind.LPAREN: "(", TokenKind.RPAREN: ")", TokenKind.LBRACKET: "[",
    TokenKind.RBRACKET: "]",
}

# How the token kinds without a fixed text are described in messages.
LITERAL_DESCRIPTIONS: dict[TokenKind, str] = {
    TokenKind.ID: "a name",
    TokenKind.INT_LIT: "an integer",
    TokenKind.REAL_LIT: "a real number",
    TokenKind.STR_LIT: "a string",
    TokenKind.CHR_LIT: "a character",
}


def fixed_lexeme(kind: TokenKind) -> str | None:
    """The only possible lexeme of a keyword, operator or separator kind; None for
    names and literals, whose lexemes vary."""
    if kind in SYMBOL_LEXEMES:
        return SYMBOL_LEXEMES[kind]
    if kind.value.lower() in KEYWORDS:
        return kind.value.lower()
    return None


# The kinds the parser receives (everything except the internal COMMENT and EOF).
PARSER_TOKEN_KINDS: list[TokenKind] = [
    kind for kind in TokenKind if kind not in (TokenKind.COMMENT, TokenKind.EOF)
]


@dataclass(frozen=True)
class Token:
    """One token: its kind, the exact source text, its attribute value and position.

    `value` is an int for INT_LIT, a float for REAL_LIT, the decoded text for STR_LIT and
    CHR_LIT, True/False for ON/OFF, the name for ID, and None otherwise.
    """

    kind: TokenKind
    lexeme: str
    value: int | float | str | bool | None
    line: int
    col: int
