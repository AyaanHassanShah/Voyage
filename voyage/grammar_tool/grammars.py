"""The demonstration grammars G1 to G5 and VOY.

PDF phase: Phase 3 (parsing technique demonstrations).
Concept: the standard textbook grammars for each parsing technique (Dragon Book
examples 4.8, 4.20, 4.48, 4.54 and 4.58), plus Voyage's own expression levels.

G1  the expression grammar: left recursion, FIRST/FOLLOW, LL(1), recursive descent,
    operator precedence, LR(0) conflicts that SLR resolves (12 LR(0) states).
G2  Voyage's `if ... end` / `if ... else ... end`: left factoring and dangling else.
G3  SLR(1) shift/reduce conflict that CLR(1) and LALR(1) avoid.
G4  CLR(1) is fine but merging states for LALR(1) creates a reduce/reduce conflict.
G5  canonical LR(1) has 10 states, LALR(1) has 7.
VOY Voyage's stratified expression grammar (SPEC section 5) over id, num and ( ).
"""

from voyage.grammar_tool.grammar import Grammar, parse_grammar

GRAMMAR_TEXTS: dict[str, str] = {
    "G1": """
        E -> E + T | T
        T -> T * F | F
        F -> ( E ) | id
    """,
    "G2": """
        S -> if C then L end | if C then L else L end | id = E .
        L -> S L | eps
        C -> id
        E -> id | num
    """,
    "G3": """
        S -> L = R | R
        L -> * R | id
        R -> L
    """,
    "G4": """
        S -> a A d | b B d | a B e | b A e
        A -> c
        B -> c
    """,
    "G5": """
        S -> C C
        C -> c C | d
    """,
    "VOY": """
        Or -> Or or And | And
        And -> And and Not | Not
        Not -> not Not | Eq
        Eq -> Rel == Rel | Rel != Rel | Rel
        Rel -> Add < Add | Add > Add | Add <= Add | Add >= Add | Add
        Add -> Add + Mul | Add - Mul | Mul
        Mul -> Mul * Unary | Mul / Unary | Mul % Unary | Unary
        Unary -> - Unary | Prim
        Prim -> ( Or ) | id | num
    """,
}

DESCRIPTIONS: dict[str, str] = {
    "G1": "expression grammar (left recursion, LL(1), recursive descent, operator "
          "precedence, LR(0) vs SLR)",
    "G2": "Voyage if subset (left factoring, dangling else)",
    "G3": "SLR(1) conflict that CLR(1) and LALR(1) avoid",
    "G4": "LALR(1) reduce/reduce conflict that CLR(1) avoids",
    "G5": "canonical LR(1) 10 states vs LALR(1) 7 states",
    "VOY": "Voyage expression levels (SPEC section 5)",
}

# A sentence of each grammar, used for the parse traces.
SAMPLE_INPUTS: dict[str, str] = {
    "G1": "id + id * id",
    "G2": "if id then id = num . else id = id . end",
    "G3": "* id = id",
    "G4": "b c e",
    "G5": "c d d",
    "VOY": "id + num * ( id - num ) < id and not id == num",
}

GRAMMAR_NAMES: list[str] = list(GRAMMAR_TEXTS)


def get_grammar(name: str) -> Grammar:
    """The demo grammar with this name (case does not matter)."""
    key = name.upper()
    if key not in GRAMMAR_TEXTS:
        raise KeyError(f"unknown grammar {name!r}; choose one of {', '.join(GRAMMAR_NAMES)}")
    return parse_grammar(key, GRAMMAR_TEXTS[key])
