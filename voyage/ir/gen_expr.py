"""TAC generation for expressions: values, array addresses, calls and jumping code.

PDF phase: Phase 5 (arithmetic expressions, array operations, function calls, and the
jumping code used for conditions).
Concept: the translation scheme with E.place and E.code (Lecture 11; Dragon Book 6.4):
every operator gets a new temporary, `E.place = newtemp()`, and an assignment copies it;
control flow for boolean expressions with E.true and E.false labels and short-circuit
`and`/`or` (Lecture 12; Dragon Book 6.6); the numeric method for boolean values.

`value_of(e)` emits the code of e and returns its place: a constant or a variable needs
no code, anything else ends in a new temporary T1, T2, ... `into(e, x)` then copies the
place into x (`T1 = b + c`, `a = T1`). `cond(e, true, false)` emits jumping code that
always ends in a jump to one of the two labels: a relation is `if a < b goto E.true`
followed by `goto E.false`. A boolean *value* (a condition stored, printed, passed or
returned) uses the numeric method: `if a < b goto L1`, `T1 = off`, `goto L2`, `L1:`,
`T1 = on`, `L2:`. Every value and every control statement is also recorded with the
range of instructions it produced, for the annotated trees of `--sdt`.
"""

from dataclasses import dataclass

from voyage.ir.tac import ARITHMETIC, WIDTHS, Operand, Quad, const, function, label, temp
from voyage.parser import ast
from voyage.semantic.symbols import Symbol

LITERALS = (ast.IntLit, ast.RealLit, ast.StrLit, ast.ChrLit, ast.BitLit)
RELATIONAL = {"<", ">", "<=", ">=", "==", "!="}


@dataclass
class ValueRecord:
    """One expression node: its instructions are quads[start:end], its place `place`."""

    expr: ast.Expr
    start: int
    end: int
    place: Operand


@dataclass
class ControlRecord:
    """One control statement with the attributes the SDT rules gave it (E.true = L1, ...)."""

    heading: str
    attributes: list[str]
    start: int
    end: int


def variable(symbol: Symbol) -> Operand:
    return Operand("global" if symbol.is_global else "local", symbol.ir_name)


def literal(expr: ast.Expr) -> Operand:
    return const(expr.value, expr.vtype.name)


class ExpressionGenerator:
    def __init__(self) -> None:
        self.quads: list[Quad] = []
        self._temps = 0
        self._labels = 0
        self.current_stmt = 0       # the statement being translated (Quad.stmt)
        self.current_outer = 0      # the statement that contains it (Quad.outer)
        self.statement_count = 0    # statements numbered 1, 2, ... in the whole program
        self.values: list[ValueRecord] = []
        self.controls: list[ControlRecord] = []

    def start_function(self) -> None:
        """Temporaries and labels are numbered from 1 in every function."""
        self.quads = []
        self._temps = 0
        self._labels = 0
        self.values = []
        self.controls = []

    def new_temp(self) -> Operand:
        """The lecture's newtemp()."""
        self._temps += 1
        return temp(self._temps)

    def new_label(self) -> Operand:
        """The lecture's newlabel()."""
        self._labels += 1
        return label(self._labels)

    def emit(self, op: str, arg1: Operand | None = None, arg2: Operand | None = None,
             result: Operand | None = None, node: ast.Node | None = None) -> None:
        """The lecture's gen(...)."""
        line, col = (node.line, node.col) if node is not None else (0, 0)
        self.quads.append(Quad(op, arg1, arg2, result, line, col, stmt=self.current_stmt,
                               outer=self.current_outer))

    def place_label(self, target: Operand, note: str = "") -> None:
        self.emit("label", result=target)
        self.quads[-1].note = note

    # --- values -------------------------------------------------------------------------

    def addr(self, expr: ast.Expr) -> Operand:
        return self.value_of(expr)

    def into(self, expr: ast.Expr, dest: Operand) -> Operand:
        """S -> id = E: E.code, then gen(id.place '=' E.place)."""
        self.emit("copy", self.value_of(expr), result=dest)
        return dest

    def value_of(self, expr: ast.Expr) -> Operand:
        """Emit E.code and return E.place (recorded for --sdt)."""
        start = len(self.quads)
        place = self._compute(expr)
        self.values.append(ValueRecord(expr, start, len(self.quads), place))
        return place

    def _compute(self, expr: ast.Expr) -> Operand:
        if isinstance(expr, LITERALS):
            return literal(expr)                      # E -> num: E.place = num.val
        if isinstance(expr, ast.NameRef):
            return variable(expr.symbol)              # E -> id: E.place = lookup(id)
        if isinstance(expr, ast.IndexRef):
            array, offset = self.element(expr)
            target = self.new_temp()
            self.emit("load", array, offset, target, expr)
            return target
        if isinstance(expr, ast.Call):
            return self.call(expr, want_result=True)
        if isinstance(expr, ast.Cast):
            if not expr.implicit and expr.operand.vtype.name == expr.type_name:
                return self.value_of(expr.operand)    # identity cast: no code (D31)
            return self._unary_op(expr.type_name, expr.operand, expr)
        if isinstance(expr, ast.Unary):
            return self._unary_op("neg" if expr.op == "-" else "not", expr.operand, expr)
        if isinstance(expr, ast.Binary) and expr.op in ARITHMETIC:
            # E -> E1 op E2: E.place = newtemp(); gen(E.place = E1.place op E2.place)
            left = self.value_of(expr.left)
            right = self.value_of(expr.right)
            target = self.new_temp()
            self.emit(expr.op, left, right, target, expr)
            self.quads[-1].type_name = expr.vtype.name
            return target
        return self.boolean_value(expr)               # relations, and, or, in

    def _unary_op(self, op: str, operand_expr: ast.Expr, node: ast.Expr) -> Operand:
        """E -> - E1 (and not, casts): E.place = newtemp(); gen(E.place = op E1.place)."""
        operand = self.value_of(operand_expr)
        target = self.new_temp()
        self.emit(op, operand, result=target, node=node)
        self.quads[-1].type_name = node.vtype.name
        return target

    def element(self, expr: ast.IndexRef) -> tuple[Operand, Operand]:
        """Check the index and compute the byte offset of `a[i]`: (array, offset)."""
        array = variable(expr.symbol)
        index = self.value_of(expr.index)
        self.emit("boundscheck", array, index, node=expr)
        offset = self.new_temp()
        self.emit("*", index, const(WIDTHS[expr.vtype.name], "int"), offset, expr)
        return array, offset

    def call(self, expr: ast.Call, want_result: bool) -> Operand | None:
        """param A1 ... param An, then `call f, n` (or `T = call f, n` when the result is
        used). Arguments are evaluated left to right before the first param."""
        if expr.symbol.kind == "builtin":
            array = self.value_of(expr.args[0])
            target = self.new_temp()
            self.emit("size", array, result=target, node=expr)
            return target
        args = [self.value_of(arg) for arg in expr.args]
        for arg in args:
            self.emit("param", arg, node=expr)
        target = self.new_temp() if want_result else None
        self.emit("call", function(expr.symbol.ir_name), const(len(args), "int"), target, expr)
        return target

    def boolean_value(self, expr: ast.Expr) -> Operand:
        """The numeric method with labels instead of nextstat: a relation jumps to L1 when
        it holds; otherwise T = off and jump past L1: T = on. Other conditions (and, or,
        in) use their jumping code with a false label placed before `T = off`."""
        true_label = self.new_label()
        if isinstance(expr, ast.Binary) and expr.op in RELATIONAL:
            end_label = self.new_label()
            left = self.value_of(expr.left)
            right = self.value_of(expr.right)
            self.emit("if" + expr.op, left, right, true_label, expr)
        else:
            false_label = self.new_label()
            end_label = self.new_label()
            self.cond(expr, true_label, false_label)
            self.place_label(false_label)
        target = self.new_temp()
        self.emit("copy", const(False, "bit"), result=target)
        self.emit("goto", result=end_label)
        self.place_label(true_label)
        self.emit("copy", const(True, "bit"), result=target)
        self.place_label(end_label)
        return target

    # --- jumping code (Lecture 12) ------------------------------------------------------

    def cond(self, expr: ast.Expr, true_label: Operand, false_label: Operand) -> None:
        """E.code for a condition: it always ends by jumping to E.true or E.false."""
        if isinstance(expr, ast.BitLit):
            self.emit("goto", result=true_label if expr.value else false_label)
        elif isinstance(expr, ast.Unary) and expr.op == "not":
            self.cond(expr.operand, false_label, true_label)     # not: swap true and false
        elif isinstance(expr, ast.Binary) and expr.op == "and":
            middle = self.new_label()                           # E1.true = newlabel()
            self.cond(expr.left, middle, false_label)           # E1.false = E.false
            self.place_label(middle)
            self.cond(expr.right, true_label, false_label)
        elif isinstance(expr, ast.Binary) and expr.op == "or":
            middle = self.new_label()                           # E1.false = newlabel()
            self.cond(expr.left, true_label, middle)            # E1.true = E.true
            self.place_label(middle)
            self.cond(expr.right, true_label, false_label)
        elif isinstance(expr, ast.Binary) and expr.op in RELATIONAL:
            # E -> id1 relop id2: gen('if' id1 relop id2 'goto' E.true) || gen('goto' E.false)
            left = self.value_of(expr.left)
            right = self.value_of(expr.right)
            self.emit("if" + expr.op, left, right, true_label, expr)
            self.emit("goto", result=false_label)
        elif isinstance(expr, ast.InRange):
            # value in low to high  ==  value >= low and value <= high (value computed once)
            value = self.value_of(expr.value)
            low = self.value_of(expr.low)
            high = self.value_of(expr.high)
            middle = self.new_label()
            self.emit("if>=", value, low, middle, expr)
            self.emit("goto", result=false_label)
            self.place_label(middle)
            self.emit("if<=", value, high, true_label, expr)
            self.emit("goto", result=false_label)
        else:
            value = self.value_of(expr)   # a bit variable, element or call
            self.emit("iftrue", value, result=true_label)
            self.emit("goto", result=false_label)


def label_constant(expr: ast.Expr) -> Operand:
    """The constant of an `aim` label (an int literal, possibly negative, or a chr)."""
    if isinstance(expr, ast.Unary):
        return const(-expr.operand.value, "int")
    return literal(expr)
