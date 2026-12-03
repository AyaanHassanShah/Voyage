"""Type checking of expressions: names, operators, casts and overloaded mission calls.

PDF phase: Phase 4 (type checking, type conversion, overloading and polymorphism).
Concept: a syntax-directed type checker computing a synthesized `type` attribute for each
expression (Dragon Book 6.5); coercions inserted where int widens to real (6.5.2);
overload resolution (6.5.3).

`check_expr` computes and stores `expr.vtype` bottom-up from the operand types using the
rules of SPEC section 4. Wherever an int meets a real, it wraps the int operand in an
implicit `Cast` node, so later phases see explicit conversions only. A mission call is
resolved by SPEC section 7: an exact match first, otherwise the unique candidate reachable
by widening int arguments to real. An expression that caused an error gets type ERROR,
which every later check accepts silently, so one mistake gives one message.
"""

from voyage.diagnostics import DiagnosticBag
from voyage.parser import ast
from voyage.semantic.symbols import Symbol, SymbolTable
from voyage.semantic.types import (
    BIT, CHR, ERROR, INT, REAL, STR, VOID, VoyType, can_widen, cast_allowed,
    cast_sources_text, element_type, equivalent, is_numeric, scalar,
)

ARITHMETIC = {"+", "-", "*", "/", "%"}
ORDERING = {"<", ">", "<=", ">="}
EQUALITY = {"==", "!="}
LOGICAL = {"and", "or"}


def arithmetic_type(op: str, left: VoyType, right: VoyType) -> tuple[VoyType, str | None]:
    """Result type of `left op right` for + - * / %, and the error code if the operands
    do not fit (S314 for % on reals, S312 otherwise). Operands are not ERROR here."""
    if op == "%":
        if left == INT and right == INT:
            return INT, None
        if is_numeric(left) and is_numeric(right):
            return ERROR, "S314"
        return ERROR, "S312"
    if is_numeric(left) and is_numeric(right):
        if left == INT and right == INT:
            return INT, None
        return REAL, None
    if op == "+" and left == STR and right == STR:
        return STR, None
    return ERROR, "S312"


def int_literal_value(expr: ast.Expr) -> int | None:
    """The value of an integer literal, where a minus sign directly in front of an int
    literal counts as part of it (the parser stores `-2` as Unary('-', IntLit 2))."""
    if isinstance(expr, ast.IntLit):
        return expr.value
    if isinstance(expr, ast.Unary) and expr.op == "-" and isinstance(expr.operand, ast.IntLit):
        return -expr.operand.value
    return None


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


class ExpressionChecker:
    def __init__(self, diagnostics: DiagnosticBag) -> None:
        self.diagnostics = diagnostics
        self.table = SymbolTable()

    def error(self, code: str, message: str, node: ast.Node) -> None:
        self.diagnostics.error(code, message, node.line, node.col)

    # --- entry points ------------------------------------------------------------------

    def check_expr(self, expr: ast.Expr) -> VoyType:
        """Type an expression (arrays and void calls allowed) and record the type."""
        vtype = self._type_of(expr)
        expr.vtype = vtype
        return vtype

    def value(self, expr: ast.Expr) -> VoyType:
        """Type an expression that must produce a single value: not a whole array (S317)
        and not a call of a mission without a result (S338)."""
        vtype = self.check_expr(expr)
        if vtype.is_array:
            self.error("S317", f"array '{expr.name}' is used without an index where a "
                               "single value is needed", expr)
            return ERROR
        if vtype == VOID:
            self.error("S338", f"mission '{expr.name}' has no result, so its call cannot "
                               "be used as a value", expr)
            return ERROR
        return vtype

    def coerce(self, expr: ast.Expr, target: VoyType) -> ast.Expr:
        """Wrap an int expression in an implicit real() when a real is expected."""
        if can_widen(expr.vtype, target):
            return ast.Cast(expr.line, expr.col, type_name="real", operand=expr,
                            vtype=REAL, implicit=True)
        return expr

    def resolve_name(self, name: str, node: ast.Node) -> list[Symbol] | None:
        """Look a name up; report S303 or S304 if it is not visible."""
        symbols = self.table.lookup(name)
        if symbols is None:
            later = self.table.declared_later(name)
            if later is not None:
                self.error("S304", f"'{name}' is used before its declaration on line {later}",
                           node)
            else:
                self.error("S303", f"undeclared name '{name}'", node)
        return symbols

    # --- expressions -------------------------------------------------------------------

    def _type_of(self, expr: ast.Expr) -> VoyType:
        if isinstance(expr, ast.IntLit):
            return INT
        if isinstance(expr, ast.RealLit):
            return REAL
        if isinstance(expr, ast.StrLit):
            return STR
        if isinstance(expr, ast.ChrLit):
            return CHR
        if isinstance(expr, ast.BitLit):
            return BIT
        if isinstance(expr, ast.NameRef):
            return self._variable(expr)
        if isinstance(expr, ast.IndexRef):
            return self._element(expr)
        if isinstance(expr, ast.Call):
            return self.check_call(expr)
        if isinstance(expr, ast.Cast):
            return self._cast(expr)
        if isinstance(expr, ast.Unary):
            return self._unary(expr)
        if isinstance(expr, ast.Binary):
            return self._binary(expr)
        if isinstance(expr, ast.InRange):
            return self._in_range(expr)
        return ERROR   # an array literal outside a declaration cannot be parsed

    def _variable_symbol(self, name: str, node: ast.Node) -> Symbol | None:
        symbols = self.resolve_name(name, node)
        if symbols is None:
            return None
        if symbols[0].is_mission:
            self.error("S305", f"'{name}' is a mission; call it with parentheses, "
                               f"e.g. {name}(...)", node)
            return None
        self.table.note_use(symbols[0], node.line)
        return symbols[0]

    def _variable(self, expr: ast.NameRef) -> VoyType:
        symbol = self._variable_symbol(expr.name, expr)
        if symbol is None:
            return ERROR
        expr.symbol = symbol
        return symbol.type

    def _element(self, expr: ast.IndexRef) -> VoyType:
        symbol = self._variable_symbol(expr.name, expr)
        index_type = self.value(expr.index)
        if index_type not in (INT, ERROR):
            self.error("S373", f"an array index must be an int, not {index_type}", expr.index)
        if symbol is None or symbol.type == ERROR:
            return ERROR
        expr.symbol = symbol
        if not symbol.type.is_array:
            self.error("S316", f"'{expr.name}' is not an array, so it cannot be indexed", expr)
            return ERROR
        return element_type(symbol.type)

    def _cast(self, expr: ast.Cast) -> VoyType:
        operand = self.value(expr.operand)
        if operand != ERROR and not cast_allowed(expr.type_name, operand):
            self.error("S320", f"cannot cast {operand} to {expr.type_name}; "
                               f"{expr.type_name}() accepts {cast_sources_text(expr.type_name)}",
                       expr)
        return scalar(expr.type_name)

    def _unary(self, expr: ast.Unary) -> VoyType:
        operand = self.value(expr.operand)
        if expr.op == "not":
            if operand not in (BIT, ERROR):
                self.error("S312", f"operator 'not' cannot be applied to {operand}", expr)
            return BIT
        if operand == ERROR:
            return ERROR
        if not is_numeric(operand):
            self.error("S312", f"operator '-' cannot be applied to {operand}", expr)
            return ERROR
        return operand

    def _widen_operands(self, expr: ast.Binary, left: VoyType, right: VoyType) -> None:
        if left == REAL or right == REAL:
            expr.left = self.coerce(expr.left, REAL)
            expr.right = self.coerce(expr.right, REAL)

    def _binary(self, expr: ast.Binary) -> VoyType:
        left = self.value(expr.left)
        right = self.value(expr.right)
        op = expr.op
        mismatch = f"operator '{op}' cannot be applied to {left} and {right}"
        if op in LOGICAL:
            if left not in (BIT, ERROR) or right not in (BIT, ERROR):
                if ERROR not in (left, right):
                    self.error("S312", mismatch, expr)
            return BIT
        if ERROR in (left, right):
            return BIT if op in ORDERING or op in EQUALITY else ERROR
        if op in EQUALITY or op in ORDERING:
            both_numbers = is_numeric(left) and is_numeric(right)
            if both_numbers:
                self._widen_operands(expr, left, right)
            elif op in ORDERING and not (left == CHR and right == CHR):
                self.error("S312", mismatch, expr)
            elif op in EQUALITY and not equivalent(left, right):
                self.error("S312", mismatch, expr)
            return BIT
        result, code = arithmetic_type(op, left, right)
        if code == "S314":
            self.error("S314", f"operator '%' needs int operands, not {left} and {right}", expr)
        elif code is not None:
            self.error("S312", mismatch, expr)
        elif result == REAL:
            self._widen_operands(expr, left, right)
        return result

    def _in_range(self, expr: ast.InRange) -> VoyType:
        types = [self.value(expr.value), self.value(expr.low), self.value(expr.high)]
        if ERROR in types:
            return BIT
        if all(is_numeric(t) for t in types):
            if REAL in types:
                expr.value = self.coerce(expr.value, REAL)
                expr.low = self.coerce(expr.low, REAL)
                expr.high = self.coerce(expr.high, REAL)
        elif not all(t == CHR for t in types):
            self.error("S312", "'in ... to' needs three numbers or three chr values, not "
                               f"{types[0]}, {types[1]} and {types[2]}", expr)
        return BIT

    # --- mission calls -----------------------------------------------------------------

    def check_call(self, call: ast.Call) -> VoyType:
        arg_types = []
        for arg in call.args:
            arg_type = self.check_expr(arg)   # whole arrays are allowed as arguments
            if arg_type == VOID:
                self.error("S338", f"mission '{arg.name}' has no result, so its call "
                                   "cannot be used as a value", arg)
                arg_type = ERROR
            arg_types.append(arg_type)
        symbols = self.resolve_name(call.name, call)
        if symbols is None:
            return ERROR
        if not symbols[0].is_mission:
            self.error("S305", f"'{call.name}' is a variable, not a mission, so it cannot "
                               "be called", call)
            return ERROR
        if symbols[0].kind == "builtin":
            self.table.note_use(symbols[0], call.line)
            return self._size_call(call, symbols[0], arg_types)
        chosen = self._resolve_overload(call, symbols, arg_types)
        if chosen is None:
            return ERROR
        self.table.note_use(chosen, call.line)
        call.symbol = chosen
        call.args = [self.coerce(arg, param) for arg, param in zip(call.args, chosen.params)]
        return chosen.type

    def _size_call(self, call: ast.Call, builtin: Symbol, arg_types: list[VoyType]) -> VoyType:
        call.symbol = builtin
        if len(arg_types) != 1:
            self.error("S330", f"'size' takes 1 argument, but {len(arg_types)} were given", call)
        elif arg_types[0] != ERROR and not arg_types[0].is_array:
            self.error("S331", f"'size' needs an array argument, not {arg_types[0]}", call)
        return INT

    def _resolve_overload(self, call: ast.Call, symbols: list[Symbol],
                          arg_types: list[VoyType]) -> Symbol | None:
        """SPEC section 7: exact match, else the unique match after widening int to real."""
        name = call.name
        count = len(arg_types)
        candidates = [s for s in symbols if len(s.params) == count]
        if not candidates:
            if len(symbols) == 1:
                self.error("S330", f"mission '{name}' takes {len(symbols[0].params)} "
                                   f"argument(s), but {count} were given", call)
            else:
                self.error("S330", f"no mission '{name}' takes {count} argument(s)", call)
            return None
        if ERROR in arg_types:
            return candidates[0] if len(candidates) == 1 else None
        exact = [s for s in candidates
                 if all(equivalent(a, p) for a, p in zip(arg_types, s.params))]
        if exact:
            return exact[0]
        widened = [s for s in candidates
                   if all(equivalent(a, p) or can_widen(a, p) for a, p in zip(arg_types, s.params))]
        if len(widened) == 1:
            return widened[0]
        shown = ", ".join(str(t) for t in arg_types)
        if len(widened) > 1:
            quantity = "both" if len(widened) == 2 else "all"
            self.error("S332", f"call '{name}({shown})' is ambiguous: "
                               f"{_join([s.signature() for s in widened])} {quantity} match "
                               "after widening int to real", call)
            return None
        self.error("S331", f"no mission '{name}' accepts arguments of types ({shown})", call)
        return None
