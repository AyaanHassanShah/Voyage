"""Builds docs/report/04_semantic.md: SDD/SDT, type rules, overloading and the symbol
table, with examples generated from examples/sample.voy.

PDF phase: Phase 4 (syntax-directed translation and semantic analysis).
Concept: presentation; every example is produced by running the real checker. The
lecture-format sections (Lectures 10 and 11) come from `lecture_sections.py`.
"""

from pathlib import Path

from voyage.diagnostics import ERROR_CODES, DiagnosticBag
from voyage.lexer.scanner import scan
from voyage.parser import ast
from voyage.parser.grammar import parse_tokens
from voyage.semantic.checker import check_program
from voyage.semantic.dag import format_dag
from voyage.semantic.lecture_sections import (
    dag_section, symbol_table_section, syntax_tree_section, type_checking_section,
)
from voyage.semantic.sdd import annotated_tree, array_initializer_steps, loop_label_steps
from voyage.semantic.symbols import SymbolTable
from voyage.semantic.types import CAST_SOURCES

ROOT = Path(__file__).resolve().parents[2]
SHOWCASE_DAG = "a + a * (b - c) + (b - c) * d"


def analyze(source: str) -> tuple[ast.Program, SymbolTable]:
    """Scan, parse and check a program that is known to be correct."""
    bag = DiagnosticBag()
    program = parse_tokens(scan(source, bag), bag)
    table = check_program(program, bag)
    if bag.has_errors():
        raise ValueError("report example has errors: " + "; ".join(bag.format_all("example")))
    return program, table


def _parse_expression(text: str) -> ast.Expr:
    bag = DiagnosticBag()
    program = parse_tokens(scan(f"launch\n  beam {text}.\nhalt\n", bag), bag)
    return program.items[0].body[0].items[0]


def _block(lines: list[str]) -> list[str]:
    return ["```"] + lines + ["```", ""]


SDD_EXPRESSIONS = [
    "| Production | Semantic rules |",
    "|---|---|",
    "| E -> E1 + T | E.type = if E1.type = int and T.type = int then int else if both are numbers then real (widen the int side) else if both str then str else error S312; E.val = E1.val + T.val |",
    "| E -> E1 - T, T -> T1 * F, T -> T1 / F | as for +, without the str case; int / int truncates toward zero |",
    "| T -> T1 % F | T.type = int if both are int; error S314 if a real is involved; T.val = T1.val % F.val (sign of the dividend) |",
    "| R -> A1 rel A2 | R.type = bit if both are numbers (widened) or both chr, else error S312 |",
    "| Q -> R1 == R2 | Q.type = bit if the types are equivalent or both numbers, else error S312 |",
    "| N -> not N1, A -> A1 and N, O -> O1 or A | result bit; every operand must be bit |",
    "| R -> A in A1 to A2 | R.type = bit; all three numbers or all three chr |",
    "| U -> - U1 | U.type = U1.type if it is a number, else error S312; U.val = - U1.val |",
    "| P -> ( E ) | P.type = E.type; P.val = E.val |",
    "| P -> INT_LIT / REAL_LIT / STR_LIT / CHR_LIT / on / off | P.type = int / real / str / chr / bit; P.val = the literal |",
    "| P -> id | P.type = lookup(id).type (S303/S304 if not visible, S305 if a mission) |",
    "| P -> id [ E ] | P.type = element type of lookup(id).type (S316 if not an array); E.type must be int (S373) |",
    "| P -> T ( E ) | P.type = T; E.type must be in the cast table for T (S320) |",
    "| P -> id ( args ) | P.type = result type of the overload chosen for the argument types |",
]

SDD_STATEMENTS = [
    "| Production | Semantic rules |",
    "|---|---|",
    "| D -> T id . | enter(id, T.type) in the current scope (S301 if already there, S302 for size) |",
    "| D -> T id = E . | E.type must widen to T.type (S311); enter(id, T.type) |",
    "| D -> T id [ n ] = [ L ] . | L.inh = T.type (inherited); n must be a positive int literal (S370); count(L) <= n (S371); enter(id, array of T.type) |",
    "| L -> L1 , E | L1.inh = L.inh; E.type must widen to L.inh (S311) |",
    "| S -> ref = E . | E.type must widen to ref.type (S310); ref must not be a whole array (S315) or the loop variable (S352) |",
    "| S -> if E then S1 elif E2 then S2 else S3 end | E.type = bit and E2.type = bit (S313); S1, S2, S3 each get a new scope |",
    "| S -> orbit while E S1 end | E.type = bit; S1.break = new label; S1.next = label of the test; S1 gets a new scope |",
    "| S -> orbit id from A1 to A2 by k S1 end | A1, A2 int (S356); k a nonzero int literal (S350, S351); enter(id, int) in the loop scope; S1.break, S1.next = labels after the loop and of the step |",
    "| S -> eject . / skip . | jump to S.break / S.next; error S354/S355 if there is no enclosing loop |",
    "| S -> land E . | E.type must widen to the mission's result type (S334, S335, S336, S342) |",
]

SDT_EXAMPLE = [
    "E  -> E1 + T     { E.type = arith(E1.type, T.type, '+');",
    "                   if E.type = real then widen(E1); widen(T) }",
    "E  -> T          { E.type = T.type }",
    "D  -> T id       { D.type = T.type }   = [ { L.inh = D.type }   L ]   .",
    "                   { enter(id, D.type) }",
    "S  -> orbit while { S1.break = newlabel(); S1.next = newlabel() }",
    "      E          { check(E.type = bit) }",
    "      S1 end",
]


def render_semantic_chapter() -> str:
    source = (ROOT / "examples" / "sample.voy").read_text(encoding="utf-8")
    program, table = analyze(source)
    launch = [item for item in program.items if isinstance(item, ast.Launch)][0]
    nums = [item for item in program.items
            if isinstance(item, ast.ArrayDecl) and item.name == "nums"][0]
    done = [s for s in launch.body if isinstance(s, ast.VarDecl) and s.name == "done"][0]
    lines = [
        "# 4. Syntax-directed translation and semantic analysis (PDF Phase 4)",
        "",
        "*Generated by `python voy.py --report`; do not edit by hand.*",
        "",
        "The checker (`voyage/semantic/`) walks the AST once. It keeps a stack of scopes,",
        "gives every expression a type, inserts explicit `real(...)` nodes where an int is",
        "widened, resolves overloaded missions and reports every semantic error with its own",
        "code. Outputs: `--symbols`, `--dag`, `--sdd`.",
        "",
        "## 4.1 Abstract syntax trees and DAGs",
        "",
        "The parser's actions build the AST; `--ast` prints it as the lecture's syntax tree.",
        "",
    ]
    lines += syntax_tree_section()
    lines += [
        "A DAG shares identical subtrees. It is built by value numbering: before creating a",
        "node, look up its signature (operator, children) in a hash table and return the",
        "existing node.",
        "",
    ]
    lines += dag_section(_parse_expression(SHOWCASE_DAG))
    lines += ["The full `--dag` output for the same expression:", ""]
    lines += _block(format_dag(SHOWCASE_DAG, _parse_expression(SHOWCASE_DAG)))
    lines += [
        "## 4.2 Syntax-directed definitions (SDD)",
        "",
        "Expressions (`type` and `val` are synthesized):",
        "",
    ] + SDD_EXPRESSIONS + ["", "Declarations, assignments, conditions and loops:", ""]
    lines += SDD_STATEMENTS + [
        "",
        "## 4.3 Syntax-directed translation scheme (SDT)",
        "",
        "An SDT places the actions inside the productions, at the point where they run. The",
        "PLY grammar of Voyage is a postfix SDT: each `p_` function's body is an action at",
        "the end of its production that builds the AST node. The type-checking SDT:",
        "",
    ] + _block(SDT_EXAMPLE)
    lines += [
        "## 4.4 S-attributed definition: an annotated parse tree",
        "",
        "Only synthesized attributes, so they can be evaluated in one postorder pass",
        f"(#k is the order). From the sample, line {done.line}:",
        "",
    ] + _block(annotated_tree(done.init))
    lines += [
        "## 4.5 L-attributed definitions",
        "",
        "Inherited attributes flow from the parent and from left siblings only, so they are",
        "evaluated top-down, left to right, in one pass. Element type of an initializer list:",
        "",
    ] + _block(array_initializer_steps(nums))
    lines += ["Break and next labels inherited by loop bodies (sample `launch`):", ""]
    lines += _block(loop_label_steps("launch", launch.body))
    lines += [
        "## 4.6 Types, equivalence and conversion",
        "",
        "Scalars `int real chr str bit` use name equivalence; arrays use structural",
        "equivalence on the element type only (the size is not part of the type, so `int a[3]`",
        "can be passed to an `int x[]` parameter). The only implicit conversion is int to",
        "real, in mixed arithmetic and comparisons, assignments, initializers, arguments and",
        "`land` values; the checker makes it explicit with a `real(...)` node. Casts:",
        "",
        "| Cast | Allowed from |",
        "|---|---|",
    ]
    lines += [f"| `{target}(x)` | {', '.join(sources)} |" for target, sources in CAST_SOURCES.items()]
    lines += [
        "",
        "## 4.7 Overloading and polymorphism",
        "",
        "Missions may share a name if their parameter types differ. A call picks an exact",
        "match, otherwise the single candidate reachable by widening int arguments to real",
        "(two or more: S332 ambiguous; none: S331). Overloaded missions get mangled names for",
        "TAC and target code. The operator `+` is overloaded by the compiler for int, real",
        "and str (ad-hoc polymorphism). In the sample, `add(2.5, 1)` has no exact match and",
        "resolves to `add(real, real)` with `1` widened.",
        "",
        "## 4.8 Symbol table and scopes",
        "",
        "A stack of scopes; lookup searches from the innermost scope outward (shadowing);",
        "declaration checks only the innermost scope (redeclaration). Closed scopes are kept",
        "for `--symbols`. Every variable gets a unique IR name (`i`, `i.2`, ...).",
        "",
    ] + symbol_table_section(table)
    lines += ["The same scopes as a nested listing (`--symbols-detail`):", ""]
    lines += _block(table.format())
    lines += [
        "## 4.9 Returns",
        "",
        "A mission with a result must not reach `end` without `land`: its last statement must",
        "be a `land`, an `if` with an `else` whose branches all end that way, or an `aim` with",
        "a `miss` whose arms all do (applied recursively, `voyage/semantic/returns.py`).",
        "",
        "## 4.10 Semantic errors",
        "",
        "| Code | Group | Error |",
        "|---|---|---|",
    ]
    lines += [f"| {code} | {entry.group} | {entry.title} |"
              for code, entry in ERROR_CODES.items() if entry.phase == "semantic"]
    lines += ["", "Each code has an example program in `docs/report/error_codes.md` and a golden "
              "test in `tests/programs/errors/`.", ""]
    example, _ = analyze("launch\n  bit b = (8 + 8) == 8.\nhalt\n")
    lines += ["## 4.11 Type checking as an SDT", ""]
    lines += type_checking_section(example.items[0].body[0].init)
    return "\n".join(lines)


def write_semantic_report(report_dir: Path) -> list[Path]:
    path = report_dir / "04_semantic.md"
    path.write_text(render_semantic_chapter(), encoding="utf-8", newline="\n")
    return [path]
