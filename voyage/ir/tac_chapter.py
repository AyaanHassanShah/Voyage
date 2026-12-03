"""Builds docs/report/05_tac.md: the translation scheme of every construct, each shown with
a small Voyage snippet and the three-address code the compiler generates for it, then the
lecture material: quadruples, triples, indirect triples, place/code SDT, control flow.

PDF phase: Phase 5 (intermediate code generation).
Concept: presentation; every listing is produced by the real generator. The listings use
the lecture style of `--tac` (`lecture_tac.py`); the Lecture 11 and 12 sections come from
`tac_lecture_sections.py`.
"""

from pathlib import Path

from voyage.diagnostics import DiagnosticBag
from voyage.ir.gen import generate_tac
from voyage.ir.lecture_tac import format_lecture_listing
from voyage.ir.tac import WIDTHS, TACProgram
from voyage.ir.tac_lecture_sections import (
    boolean_value_section, control_flow_section, representations_section,
    translation_scheme_section,
)
from voyage.lexer.scanner import scan
from voyage.parser.grammar import parse_tokens
from voyage.semantic.checker import check_program


def compile_to_tac(source: str) -> TACProgram:
    """Front end plus TAC generation for a program known to be correct."""
    bag = DiagnosticBag()
    program = parse_tokens(scan(source, bag), bag)
    if not bag.has_errors():
        check_program(program, bag)
    if bag.has_errors():
        raise ValueError("snippet has errors: " + "; ".join(bag.format_all("snippet")))
    return generate_tac(program)


# (title, explanation of the scheme, snippet)
SNIPPETS: list[tuple[str, str, str]] = [
    ("Declarations",
     "A declaration reserves storage (`alloc`, shown only by `--tac-detail`); one without "
     "an initializer gets the type's default value, which the listing does not show. An "
     "array's initializer list is stored element by element at byte offsets.",
     "int x.\nreal r = 2.5.\nint a[3] = [7, 8].\nlaunch\nhalt\n"),
    ("Arithmetic expressions",
     "Each operator writes a new temporary T1, T2, ... (E.place = newtemp()) and the "
     "assignment copies the last one. An int operand of a real operation is converted "
     "with `real(...)` first.",
     "launch\n  int a = 2.\n  int b = 3.\n  real c = a * b + 4 / 2.5.\nhalt\n"),
    ("IF-ELSE and nested conditions",
     "A condition jumps to E.true or E.false; `and` and `or` short-circuit with a new "
     "label between their operands; `not` swaps the two labels; `elif` is an `if` inside "
     "the else part, and every branch ends with `goto S.next`.",
     "launch\n  int x = 5.\n  if x > 0 and x < 10 then beam 'small'.\n"
     "  elif x == 10 or x == 20 then beam 'round'.\n  else\n"
     "    if not (x < 0) then beam 'big'. end\n  end\nhalt\n"),
    ("SWITCH-CASE (`aim`)",
     "The lecture's layout: the subject is copied to a temporary, `goto` the test block, "
     "each case body under its label followed by `goto` the last label (the `miss` body "
     "last), then the tests `if T == v goto Lk` and a jump to `miss` (or past the "
     "statement). There is no fallthrough.",
     "launch\n  int d = 2.\n  aim d\n    hit 1, 2 beam 'low'.\n    hit 3 beam 'three'.\n"
     "    miss beam 'other'.\n  end\nhalt\n"),
    ("FOR loop (`orbit ... from`)",
     "The bounds are evaluated once; S.begin tests `i <= limit` (`i >= limit` for a "
     "negative step); `skip` jumps to the step (S1.next) and `eject` to S.next.",
     "launch\n  orbit i from 1 to 9 by 2\n    if i == 5 then skip. end\n    beam i.\n  end\nhalt\n"),
    ("WHILE loop",
     "S.begin: E.code, E.true: S1.code, goto S.begin, S.next:. `skip` jumps to S.begin.",
     "launch\n  int n = 3.\n  orbit while n > 0\n    n -= 1.\n  end\nhalt\n"),
    ("DO-WHILE loop",
     "The body runs first; `skip` jumps to the test (S1.next), whose E.true is S.begin.",
     "launch\n  int n = 0.\n  orbit\n    n += 1.\n  again while n < 3.\nhalt\n"),
    ("Count loop (`orbit n times`)",
     "A hidden counter runs from 0 while it is less than the count; `skip` jumps to the "
     "counter increment.",
     "launch\n  orbit 3 times\n    beam 'go'.\n  end\nhalt\n"),
    ("Functions and calls",
     "Arguments are evaluated left to right, then passed with `param A1 ... param An`, then "
     "`call f, n` (or `T = call f, n`). `land` becomes `return`. Overloaded missions use "
     "their mangled names.",
     "mission int add(int a, int b)\n  land a + b.\nend\nmission real add(real a, real b)\n"
     "  land a + b.\nend\nlaunch\n  beam add(1, 2), add(1.5, 2).\nhalt\n"),
    ("Array operations",
     f"`a[i]` checks the index (`boundscheck`), computes the byte offset `T = i * width` "
     f"(widths: {', '.join(f'{k} {v}' for k, v in WIDTHS.items())}) and loads or stores "
     "`a[T]`. `size(a)` reads the array's length.",
     "launch\n  int a[4].\n  int i = 1.\n  a[i] = a[i + 1] + size(a).\n  swap a[0], a[3].\nhalt\n"),
    ("Input and output",
     "Written as calls: `listen x` is `x = call read_int, 0`; each item of `beam` is "
     "`param v` and `call print, 1`, and the line ends with `call println, 0`.",
     "launch\n  int x.\n  listen x.\n  beam 'x is', x.\nhalt\n"),
]


def render_tac_chapter() -> str:
    lines = [
        "# 5. Intermediate code generation (PDF Phase 5)",
        "",
        "*Generated by `python voy.py --report`; do not edit by hand.*",
        "",
        "Voyage compiles the checked AST into three-address code (TAC) stored as quadruples",
        "`(op, arg1, arg2, result)` (`voyage/ir/`). `python voy.py prog.voy --tac` prints it",
        "the way Lectures 11 and 12 write it: temporaries `T1, T2, ...`, labels `L1, L2, ...`",
        "on their own line, instructions indented, input and output as calls. Temporaries",
        "and labels are numbered from 1 in every function. `--tac-detail` shows every",
        "instruction as stored (numbered, with `begin`, `end`, `alloc`, `read`, `print`).",
        "The TAC interpreter (`voyage/ir/tac_interp.py`) runs this code; it is the reference",
        "against which the optimizer is tested.",
        "",
    ]
    for number, (title, scheme, snippet) in enumerate(SNIPPETS, start=1):
        program = compile_to_tac(snippet)
        lines += [f"## 5.{number} {title}", "", scheme, "", "```", snippet.rstrip("\n"), "```",
                  "", "```"] + format_lecture_listing(program) + ["```", ""]
    base = len(SNIPPETS)
    lines += [f"## 5.{base + 1} Quadruples, triples and indirect triples", ""]
    lines += representations_section()
    lines += [f"## 5.{base + 2} Syntax-directed translation with place and code", ""]
    lines += translation_scheme_section()
    lines += [f"## 5.{base + 3} Control flow: E.true, E.false, S.begin, S.next", ""]
    lines += control_flow_section()
    lines += [f"## 5.{base + 4} Boolean values", ""] + boolean_value_section()
    return "\n".join(lines)


def write_tac_report(report_dir: Path) -> list[Path]:
    path = report_dir / "05_tac.md"
    path.write_text(render_tac_chapter(), encoding="utf-8", newline="\n")
    return [path]
