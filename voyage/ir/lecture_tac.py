"""Three-address code as the lectures write it: the `--tac` listing, quadruples, triples
and indirect triples.

PDF phase: Phase 5 (three-address code, quadruples, triples, indirect triples).
Concept: the representations of three-address code (Lecture 11; Dragon Book 6.2.2-6.2.3).

The TAC itself does not change; this module only shows it. Each instruction becomes one
or more display instructions: `begin`, `end`, `alloc` and default initializations are not
shown; input and output are calls (`n = call read_int, 0`; `param x`, `call print, 1`;
`call println, 0`); unary minus is operator `U`. The listing puts labels on their own
line and indents instructions by 4 spaces. Quadruples list (operator, arg1, arg2,
result). Triples have no result field: a temporary is named by the number of the triple
that computed it, a label by the number of the triple that follows it, and a copy is
`= x (k)`. Indirect triples number the triples from 20 and keep a separate sequence.
"""

from dataclasses import dataclass

from voyage.ir.tac import RELATIONAL, Quad, TACFunction, TACProgram
from voyage.semantic.symbol_view import pipe_table

HIDDEN = {"begin", "end", "alloc"}
INDIRECT_BASE = 20     # the lecture's indirect triples start at statement (20)


@dataclass
class Instruction:
    """One displayed instruction: the quadruple fields and the listing text."""

    op: str
    arg1: str = ""
    arg2: str = ""
    result: str = ""
    text: str = ""
    note: str = ""          # "test" / "last" on the switch's labels
    temp_result: bool = False   # the result is a temporary (not a Voyage variable)

    @property
    def is_label(self) -> bool:
        return self.op == "label"


def _s(operand: object) -> str:
    return "" if operand is None else str(operand)


def _io_instructions(quad: Quad) -> list[Instruction]:
    """read, print and println written as calls, in the style of the call example."""
    if quad.op == "read":
        reader = f"read_{quad.arg1.value[0]}"
        target = quad.result.text
        return [Instruction("call", reader, "0", target, f"{target} = call {reader}, 0",
                            temp_result=quad.result.kind == "temp")]
    if quad.op == "print":
        value = quad.arg1.text
        return [Instruction("param", value, text=f"param {value}"),
                Instruction("call", "print", "1", text="call print, 1")]
    return [Instruction("call", "println", "0", text="call println, 0")]


def _operator(quad: Quad) -> str:
    """The quadruple's operator column: `=` for a copy, `U` for unary minus, ..."""
    names = {"copy": "=", "neg": "U", "iftrue": "if", "iffalse": "ifFalse",
             "load": "=[]", "store": "[]="}
    return names.get(quad.op, quad.op)


def instructions(quads: list[Quad]) -> list[Instruction]:
    """The display instructions of a function (or of the global initialization)."""
    shown: list[Instruction] = []
    for quad in quads:
        if quad.op in HIDDEN or quad.note == "default":
            continue
        if quad.op in ("read", "print", "println"):
            shown += _io_instructions(quad)
            continue
        is_temp = quad.result is not None and quad.result.kind == "temp"
        shown.append(Instruction(_operator(quad), _s(quad.arg1), _s(quad.arg2),
                                 _s(quad.result), quad.text(), quad.note, is_temp))
    return shown


# --- the listing (B5) ---------------------------------------------------------------------

def listing_lines(shown: list[Instruction]) -> list[str]:
    """Labels on their own line (with `-- test` / `-- last` on a switch's labels), every
    other instruction indented by 4 spaces."""
    lines = []
    for instr in shown:
        if instr.is_label:
            comment = f"    -- {instr.note}" if instr.note else ""
            lines.append(f"{instr.result}:{comment}")
        else:
            lines.append(f"    {instr.text}")
    return lines


def function_title(func: TACFunction) -> str:
    return f"function {func.name}({', '.join(p.text for p in func.params)}):"


def format_lecture_listing(program: TACProgram) -> list[str]:
    """`--tac`: `global:` (only when there is something to show), then every function
    as `function f(a, b):` and its instructions, with a blank line between them."""
    sections: list[list[str]] = []
    globals_shown = instructions(program.globals)
    if globals_shown:
        sections.append(["global:"] + listing_lines(globals_shown))
    for func in program.functions:
        sections.append([function_title(func)] + listing_lines(instructions(func.quads)))
    lines: list[str] = []
    for section in sections:
        if lines:
            lines.append("")
        lines += section
    return lines


# --- quadruples, triples and indirect triples (B4) ----------------------------------------

def quadruple_rows(shown: list[Instruction]) -> list[list[str]]:
    return [[f"({n})", i.op, i.arg1, i.arg2, i.result] for n, i in enumerate(shown)]


def format_quadruples_table(shown: list[Instruction]) -> list[str]:
    return pipe_table(["", "Operator", "Opr1", "Opr2", "Result"], quadruple_rows(shown))


def _temps_defined_once(shown: list[Instruction]) -> set[str]:
    """Temporaries with a single definition: only those can be named by a triple number
    (a loop counter such as `T1 = T1 + 1` keeps its name)."""
    counts: dict[str, int] = {}
    for instr in shown:
        if instr.temp_result and instr.op != "[]=":
            counts[instr.result] = counts.get(instr.result, 0) + 1
    return {name for name, count in counts.items() if count == 1}


def triple_rows(shown: list[Instruction], base: int = 0) -> list[list[str]]:
    """(operator, arg 1, arg 2) per triple, numbered from `base`."""
    single = _temps_defined_once(shown)
    triples: list[list[str]] = []
    position_of: dict[str, int] = {}
    label_at: dict[str, int] = {}

    def ref(text: str) -> str:
        return f"({base + position_of[text]})" if text in position_of else text

    def add(op: str, first: str, second: str) -> int:
        triples.append([op, first, second])
        return len(triples) - 1

    for instr in shown:
        op = instr.op
        if instr.is_label:
            label_at[instr.result] = len(triples)
        elif op.startswith("if") and op[2:] in RELATIONAL:
            # A conditional jump is a relational triple followed by if-goto.
            test = add(op[2:], ref(instr.arg1), ref(instr.arg2))
            add("if-goto", f"({base + test})", "@" + instr.result)
        elif op in ("if", "ifFalse"):
            add(op + "-goto", ref(instr.arg1), "@" + instr.result)
        elif op == "goto":
            add("goto", "@" + instr.result, "")
        elif op == "=":
            add("=", instr.result, ref(instr.arg1))
        elif op == "[]=":
            # x[i] = y is two triples: (k) []= x i ; (k+1) = (k) y
            element = add("[]=", instr.result, ref(instr.arg1))
            add("=", f"({base + element})", ref(instr.arg2))
        elif instr.result and instr.result in single:
            position_of[instr.result] = add(op, ref(instr.arg1), ref(instr.arg2))
        elif instr.result:
            computed = add(op, ref(instr.arg1), ref(instr.arg2))
            add("=", instr.result, f"({base + computed})")
        else:
            add(op, ref(instr.arg1), ref(instr.arg2))
    for triple in triples:
        for index in (1, 2):
            if triple[index].startswith("@"):
                triple[index] = f"({base + label_at.get(triple[index][1:], len(triples))})"
    return [[f"({base + n})"] + triple for n, triple in enumerate(triples)]


def format_triples_table(shown: list[Instruction]) -> list[str]:
    return pipe_table(["Statement No", "Operator", "Arg 1", "Arg 2"], triple_rows(shown))


def indirect_rows(shown: list[Instruction]) -> list[list[str]]:
    rows = triple_rows(shown, INDIRECT_BASE)
    return [[f"({n})", row[0], "    "] + row for n, row in enumerate(rows)]


def format_indirect_table(shown: list[Instruction]) -> list[str]:
    headers = ["Sequence", "Statement No", "    ", "Statement No", "Operator", "Arg 1", "Arg 2"]
    return pipe_table(headers, indirect_rows(shown))


def _program_tables(program: TACProgram, formatter) -> list[str]:
    """One table per function (and for the global initialization, if not empty)."""
    parts: list[tuple[str, list[Instruction]]] = []
    globals_shown = instructions(program.globals)
    if globals_shown:
        parts.append(("global:", globals_shown))
    for func in program.functions:
        parts.append((function_title(func), instructions(func.quads)))
    lines: list[str] = []
    for title, shown in parts:
        if lines:
            lines.append("")
        lines += [title] + formatter(shown)
    return lines


def format_program_quadruples(program: TACProgram) -> list[str]:
    return _program_tables(program, format_quadruples_table)


def format_program_triples(program: TACProgram) -> list[str]:
    return _program_tables(program, format_triples_table)


def format_program_indirect(program: TACProgram) -> list[str]:
    return _program_tables(program, format_indirect_table)

