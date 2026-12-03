"""Chapter 5 sections in the lecture formats: the translation scheme with place and
code, the control-flow rules, boolean values, the lecture's TAC examples, and
quadruples / triples / indirect triples.

PDF phase: Phase 5 (intermediate code generation).
Concept: presentation of Lectures 11 and 12; every listing, tree and table below the
lecture's own text is produced by the real generator (`gen.py`, `sdt.py`,
`lecture_tac.py`), so the report cannot disagree with the compiler.
"""

from voyage.diagnostics import DiagnosticBag
from voyage.ir.gen import TACGenerator
from voyage.ir.lecture_tac import (
    format_indirect_table, format_quadruples_table, format_triples_table, instructions,
    listing_lines,
)
from voyage.ir.sdt import expression_item, format_item
from voyage.lexer.scanner import scan
from voyage.parser import ast
from voyage.parser.grammar import parse_tokens
from voyage.semantic.checker import check_program

LECTURE_TABLES = "a = b * -(c - d) + b * -(c - d)"
LECTURE_SDT = "a = -(b - c)"

TRANSLATION_SCHEME = [
    "| Production | Semantic Rules |",
    "|---|---|",
    "| S → id = E | id.place = lookup(id.name); if id.place ≠ null then S.code = E.code \\|\\| "
    "gen(id.place \":=\" E.place) else S.code = type_error |",
    "| E → - E1 | E.place = newtemp(); E.code = E1.code \\|\\| gen(E.place \":=\" \"-\" E1.place) |",
    "| E → E1 + E2 | E.place = newtemp(); E.code = E1.code \\|\\| E2.code \\|\\| "
    "gen(E.place \":=\" E1.place \"+\" E2.place) |",
    "| E → E1 - E2 | (same with \"-\") |",
    "| E → E1 * E2 | (same with \"*\") |",
    "| E → E1 / E2 | (same with \"/\") |",
    "| E → ( E1 ) | E.place = E1.place; E.code = E1.code |",
    "| E → id | E.place = lookup(id.name); E.code = \"\" |",
]

LECTURE_SDT_TREE = [
    "                S   S.code = \"T1 = b - c ; T2 = - T1 ; a = T2\"",
    "              / | \\",
    "          id.a  =   E ③  E.place = T2   E.code = \"T1 = b - c ; T2 = - T1\"",
    "                    / \\",
    "                   -   E ②  E.place = T1   E.code = \"T1 = b - c\"   (parentheses)",
    "                       |",
    "                       E ①  E.place = T1   E.code = \"T1 = b - c\"",
    "                     / | \\",
    "       E.place = b  E  -  E  E.place = c",
    "       E.code = \"\"  |     |  E.code = \"\"",
    "                   id.b  id.c",
]

CONTROL_RULES = [
    "S → if E then S1",
    "    E.true = newlabel(); E.false = S.next; S1.next = S.next",
    "    S.code = E.code || gen(E.true ':') || S1.code",
    "",
    "S → if E then S1 else S2",
    "    E.true = newlabel(); E.false = newlabel(); S1.next = S2.next = S.next",
    "    S.code = E.code || gen(E.true ':') || S1.code || gen('goto' S.next)",
    "             || gen(E.false ':') || S2.code",
    "",
    "S → while E do S1",
    "    S.begin = newlabel(); E.true = newlabel(); E.false = S.next; S1.next = S.begin",
    "    S.code = gen(S.begin ':') || E.code || gen(E.true ':') || S1.code || gen('goto' S.begin)",
    "",
    "E → id1 relop id2",
    "    E.code = gen('if' id1.place relop.op id2.place 'goto' E.true) || gen('goto' E.false)",
]

VOYAGE_RULES = [
    "S → if E1 then S1 elif E2 then S2 else S3 end      (an if inside the else part)",
    "    E1.true = newlabel(); E1.false = newlabel(); E2.true = newlabel();",
    "    E2.false = newlabel() (S.next without else); every branch ends with goto S.next",
    "",
    "S → orbit S1 again while E .                      (do-while)",
    "    S.begin = newlabel(); S1.next = newlabel(); E.true = S.begin; E.false = S.next",
    "    S.code = gen(S.begin ':') || S1.code || gen(S1.next ':') || E.code",
    "",
    "S → orbit id from E1 to E2 by k S1 end            (for)",
    "    S.begin = newlabel(); E.true = newlabel(); S1.next = newlabel(); E.false = S.next",
    "    S.code = E1.code || E2.code || gen(id '=' E1.place) || gen(S.begin ':')",
    "             || gen('if' id '<=' E2.place 'goto' E.true) || gen('goto' S.next)",
    "             || gen(E.true ':') || S1.code || gen(S1.next ':')",
    "             || gen(id '=' id '+' k) || gen('goto' S.begin)        (>= when k < 0)",
    "",
    "S → orbit E times S1 end                          (counted loop)",
    "    as for, with a hidden counter T = 0 and the test T < E.place",
    "",
    "E → E1 and E2    E1.true = newlabel(); E1.false = E.false; E2.true = E.true;",
    "                 E2.false = E.false; E.code = E1.code || gen(E1.true ':') || E2.code",
    "E → E1 or E2     E1.true = E.true; E1.false = newlabel(); E2.true = E.true;",
    "                 E2.false = E.false; E.code = E1.code || gen(E1.false ':') || E2.code",
    "E → not E1       E1.true = E.false; E1.false = E.true; E.code = E1.code",
    "",
    "S → eject .      gen('goto' S.next of the enclosing loop)",
    "S → skip .       gen('goto' S1.next of the enclosing loop)   (its continue point)",
]

NUMERIC_RULES = [
    "E → E1 or E2       E.value = newtemp(); gen(E.value '=' E1.value 'or' E2.value)",
    "E → E1 and E2      E.value = newtemp(); gen(E.value '=' E1.value 'and' E2.value)",
    "E → not E1         E.value = newtemp(); gen(E.value '=' 'not' E1.value)",
    "E → ( E1 )         E.value = E1.value",
    "E → id1 relop id2  E.value = newtemp();",
    "                   gen('if' id1.value relop.op id2.value 'goto' nextstat+3);",
    "                   gen(E.value '=' '0'); gen('goto' nextstat+2); gen(E.value '=' '1')",
    "E → true           E.value = newtemp(); gen(E.value '=' '1')",
    "E → false          E.value = newtemp(); gen(E.value '=' '0')",
]

# (title, Voyage statement, its declarations) for the lecture's own examples.
LECTURE_EXAMPLES = [
    ("Assignment `a = b + c * d`", "a = b + c * d.", "int a. int b. int c. int d."),
    ("If statement `if (a > b) x = 10;`", "if a > b then x = 10. end", "int a. int b. int x."),
    ("While loop `while (a < 5) { a = b + 2; }`", "orbit while a < 5\n    a = b + 2.\n  end",
     "int a. int b."),
    ("Switch with three cases", "aim x\n    hit 1 a = 10.\n    hit 2 a = 20.\n"
                                "    hit 3 a = 30.\n  end", "int a. int x."),
    ("A boolean value `b = x > 0`", "b = x > 0.", "int x. bit b."),
]


def checked_statement(text: str, declarations: str) -> ast.Stmt:
    """The last statement of `launch` after the declarations, checked."""
    source = f"launch\n  {declarations}\n  {text}\nhalt\n"
    bag = DiagnosticBag()
    program = parse_tokens(scan(source, bag), bag)
    if not bag.has_errors():
        check_program(program, bag)
    if bag.has_errors():
        raise ValueError("lecture example has errors: " + "; ".join(bag.format_all("ex")))
    return program.items[-1].body[-1]


def statement_listing(statement: ast.Stmt) -> list[str]:
    """The statement translated on its own, as the lectures write it."""
    generator = TACGenerator()
    generator.start_function()
    generator.statement(statement)
    return listing_lines(instructions(generator.quads))


def block(lines: list[str]) -> list[str]:
    return ["```"] + lines + ["```", ""]


def translation_scheme_section() -> list[str]:
    item = expression_item(checked_statement(LECTURE_SDT + ".", "int a. int b. int c."))
    lines = ["**Lecture 11.** The translation scheme with `place` (where the value is) and",
             "`code` (the instructions that compute it):", ""] + TRANSLATION_SCHEME
    lines += ["", f"Worked example `{LECTURE_SDT}`, interior nodes numbered in post-order:", ""]
    lines += block(LECTURE_SDT_TREE)
    lines += ["Steps:", ""] + block(item.steps)
    lines += ["`python voy.py prog.voy --sdt` prints the same for every assignment of a",
              "program (the annotated tree as an indented tree):", ""]
    return lines + block(format_item(item))


def control_flow_section() -> list[str]:
    lines = ["**Lecture 12.** The SDT rules for control flow:", ""] + block(CONTROL_RULES)
    lines += ["Voyage's other statements and operators follow the same scheme:", ""]
    lines += block(VOYAGE_RULES)
    lines += ["The lecture's examples, translated by Voyage (the declarations are left out):", ""]
    for title, text, declarations in LECTURE_EXAMPLES:
        statement = checked_statement(text, declarations)
        lines += [f"*{title}*", ""] + block(text.split("\n")) + block(statement_listing(statement))
    return lines


def boolean_value_section() -> list[str]:
    return [
        "**Lecture 12, the numeric method.** A boolean *value* (stored in a `bit`",
        "variable, printed, passed or returned) is computed into a temporary:", "",
    ] + block(NUMERIC_RULES) + [
        "Voyage uses labels instead of `nextstat + 3` (see the `b = x > 0` example above:",
        "`if x > 0 goto L1`, `T1 = off`, `goto L2`, `L1:`, `T1 = on`, `L2:`). For `and` and",
        "`or` the rule `E.value = E1.value and E2.value` would evaluate both operands. Voyage",
        "keeps the short circuit the specification requires, because the right operand may",
        "call a mission that prints: `and`/`or` values use the jumping code above with E.true",
        "and E.false placed before `T = on` and `T = off`.", "",
    ]


def representations_section() -> list[str]:
    statement = checked_statement(LECTURE_TABLES + ".", "int a. int b. int c. int d.")
    generator = TACGenerator()
    generator.start_function()
    generator.statement(statement)
    shown = instructions(generator.quads)
    lines = [f"**Lecture 11.** For `{LECTURE_TABLES}`:", ""]
    lines += block(listing_lines(shown))
    lines += ["Quadruples (operator `U` is unary minus):", ""] + block(format_quadruples_table(shown))
    lines += ["Triples (a result is named by the number of the triple that computed it):", ""]
    lines += block(format_triples_table(shown))
    lines += ["Indirect triples (the sequence points at triples numbered from 20):", ""]
    lines += block(format_indirect_table(shown))
    lines += [
        "Control flow is not in the lecture's tables. Voyage writes it as quadruples",
        "`if> | a | b | L2`, `goto | | | L2`, `label | | | L2`, `param | a | |`,",
        "`call | f | 2 | T1`, `return | T1 | |`. In triples a label becomes the number of the",
        "triple after it (`goto | (m) |`), and a conditional jump is a relational triple",
        "`(j) > a b` followed by `(k) if-goto (j) (m)`. `python voy.py prog.voy --quads",
        "--triples --indirect` prints the tables for a whole program, one per function.", "",
        "Quadruples name every result, so an instruction can be moved without changing the",
        "others; triples refer to results by position, so moving a triple changes every",
        "reference to it; indirect triples keep a separate list of pointers to the triples,",
        "so an optimizer can reorder that list without touching the triples themselves.", "",
    ]
    return lines
