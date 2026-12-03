"""Three-address code: operands, quadruples, functions, and the two printers.

PDF phase: Phase 5 (three-address code, quadruples).
Concept: three-address instructions and their quadruple representation
(op, arg1, arg2, result) (Dragon Book 6.2.1 and 6.2.2).

Every instruction has at most one operator and three addresses. An address is an
`Operand`: a variable (local or global), a compiler temporary T1, T2, ..., a constant, a
label, a function name or a type. Operands carry their kind, so a temporary T1 can never be
confused with a Voyage variable that happens to be called T1. A program is the list of
global initialization instructions plus one `TACFunction` per mission and one for
`launch`. Temporaries and labels are numbered from 1 in each function, in the order they
are created, so the listing is identical on every run.
"""

from dataclasses import dataclass, field

from voyage import ops

# Byte width of one element of each type, used for array address arithmetic t = i * width.
WIDTHS: dict[str, int] = {"int": 4, "real": 8, "chr": 1, "bit": 1, "str": 8}

RELATIONAL = ["<", ">", "<=", ">=", "==", "!="]
NEGATED = {"<": ">=", ">=": "<", ">": "<=", "<=": ">", "==": "!=", "!=": "=="}
ARITHMETIC = ["+", "-", "*", "/", "%"]
CASTS = ["int", "real", "chr", "str", "bit"]
CONDITIONAL_JUMPS = ["if" + op for op in RELATIONAL] + ["iftrue", "iffalse"]


@dataclass(frozen=True)
class Operand:
    kind: str     # "local", "global", "temp", "const", "label", "func", "type"
    text: str     # how it is printed
    value: object = None   # constants: the value; types: (scalar name, array size or None)

    def __str__(self) -> str:
        return self.text

    @property
    def is_variable(self) -> bool:
        return self.kind in ("local", "global", "temp")


def const(value: ops.Value, type_name: str) -> Operand:
    """A constant operand printed as Voyage would write it."""
    if type_name == "str":
        text = "'" + value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n") + "'"
    elif type_name == "chr":
        text = "`" + (value if value.isprintable() else f"\\{ord(value)}") + "`"
    else:
        text = ops.format_value(value)
    return Operand("const", text, value)


def type_operand(name: str, size: int | None = None) -> Operand:
    text = name if size is None else f"{name}[{size}]"
    return Operand("type", text, (name, size))


def label(number: int) -> Operand:
    return Operand("label", f"L{number}")


def temp(number: int) -> Operand:
    return Operand("temp", f"T{number}")   # capital T, as in the lectures


def function(name: str) -> Operand:
    return Operand("func", name)


@dataclass
class Quad:
    """One three-address instruction as a quadruple. `line`/`col` locate the source
    construct, for run-time error messages."""

    op: str
    arg1: Operand | None = None
    arg2: Operand | None = None
    result: Operand | None = None
    line: int = 0
    col: int = 0
    # "test"/"last": the switch's test and last labels (the listing prints a comment);
    # "default": a declaration's default initialization (the lecture listing hides it).
    note: str = ""
    # The source text of the statement this instruction starts (`while (x < limit)`,
    # `s += a[i]`); the code generator shows it as a `%` comment (Part C).
    source: str = ""
    # The statement this instruction belongs to (a number unique in the program; 0 for
    # instructions the optimizer adds). A deleted statement mark moves only to another
    # instruction of the same statement.
    stmt: int = 0
    outer: int = 0      # the statement that directly contains `stmt` (0: none)
    # The Voyage type of an arithmetic result ("int", "real", ...; "" when unknown):
    # algebraic simplification may only rewrite `x - x` and `x * 0` for ints.
    type_name: str = ""

    def text(self) -> str:
        """The readable form: `t3 = t1 * t2`, `if x < y goto L4`, ..."""
        op, a, b, r = self.op, self.arg1, self.arg2, self.result
        if op == "copy":
            return f"{r} = {a}"
        if op in ARITHMETIC or op in RELATIONAL:
            return f"{r} = {a} {op} {b}"
        if op == "neg":
            return f"{r} = - {a}"
        if op == "not":
            return f"{r} = not {a}"
        if op in CASTS:
            return f"{r} = {op}({a})"
        if op == "label":
            return f"{r}:"
        if op == "goto":
            return f"goto {r}"
        if op.startswith("if") and op[2:] in RELATIONAL:
            return f"if {a} {op[2:]} {b} goto {r}"
        if op == "iftrue":
            return f"if {a} goto {r}"
        if op == "iffalse":
            return f"ifFalse {a} goto {r}"
        if op == "param":
            return f"param {a}"
        if op == "call":
            return f"call {a}, {b}" if r is None else f"{r} = call {a}, {b}"
        if op == "return":
            return "return" if a is None else f"return {a}"
        if op == "load":
            return f"{r} = {a}[{b}]"
        if op == "store":
            return f"{r}[{a}] = {b}"
        if op == "boundscheck":
            return f"boundscheck {a}, {b}"
        if op == "size":
            return f"{r} = size {a}"
        if op == "read":
            return f"read {r} : {a}"
        if op == "print":
            return f"print {a}"
        if op == "println":
            return "println"
        if op == "alloc":
            if b is None:
                return f"alloc {r} : {a}"
            return f"alloc {r} : {a} ({b} bytes)"
        if op in ("begin", "end"):
            return f"{op} {a}"
        raise ValueError(f"unknown TAC op {op!r}")


@dataclass
class TACFunction:
    name: str                    # the mission's internal (possibly mangled) name, or "launch"
    params: list[Operand]
    quads: list[Quad] = field(default_factory=list)

    def header(self) -> str:
        return f"function {self.name}({', '.join(str(p) for p in self.params)})"


@dataclass
class TACProgram:
    globals: list[Quad]          # allocation and initialization of global variables
    functions: list[TACFunction]

    def function_named(self, name: str) -> TACFunction:
        for candidate in self.functions:
            if candidate.name == name:
                return candidate
        raise KeyError(name)


def _numbered(quads: list[Quad]) -> list[str]:
    return [f"{number:>4}  {quad.text()}" for number, quad in enumerate(quads, start=1)]


def format_listing(program: TACProgram) -> list[str]:
    """The `--tac` listing: numbered instructions, global initialization first."""
    lines = ["global initialization"] + (_numbered(program.globals) or ["   (none)"])
    for func in program.functions:
        lines += ["", func.header()] + _numbered(func.quads)
    return lines


def format_quadruples(quads: list[Quad], first: int = 1,
                      op_names: dict[str, str] | None = None) -> list[str]:
    """The same instructions as a quadruple table (op, arg1, arg2, result), numbered from
    `first`; `op_names` can show an op under another name (e.g. copy as "=")."""
    names = op_names or {}
    rows = [("#", "op", "arg1", "arg2", "result")]
    for number, quad in enumerate(quads, start=first):
        rows.append((str(number), names.get(quad.op, quad.op), str(quad.arg1 or ""),
                     str(quad.arg2 or ""), str(quad.result or "")))
    widths = [max(len(row[i]) for row in rows) for i in range(5)]
    return ["  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip()
            for row in rows]
