"""Voyage's operator semantics on values, shared by every phase that computes values.

PDF phase: Phase 4 (attribute evaluation of constants), and later Phase 5 (TAC
interpreter), Phase 6 (constant folding) and Phase 7 (the VM).
Concept: the run-time meaning of operators, kept in one place so that the compiler's
compile-time evaluation and the machine's run-time evaluation can never disagree.

Values are Python values: int for int, float for real, a one-character str for chr, str
for str and bool for bit. Integer `/` truncates toward zero and `%` takes the sign of the
dividend (C rules), so they are computed explicitly instead of with Python's flooring
`//` and `%`. Errors raise `VoyageRuntimeError` with an R4xx code.
"""

Value = int | float | str | bool

MAX_CHAR_CODE = 0x10FFFF   # the largest code chr(x) accepts (Python's Unicode range)


class VoyageRuntimeError(Exception):
    """A run-time error. The executor that catches it fills in the source position of
    the instruction that failed (0 means unknown)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.line = 0
        self.col = 0


def _is_int(value: Value) -> bool:
    # bool is a subclass of int in Python, but bit is not a number in Voyage.
    return isinstance(value, int) and not isinstance(value, bool)


def int_divide(left: int, right: int) -> int:
    """Integer division truncating toward zero: -7 / 2 = -3 (Python's -7 // 2 is -4)."""
    if right == 0:
        raise VoyageRuntimeError("R402", "division by zero")
    quotient = abs(left) // abs(right)
    if (left < 0) != (right < 0):
        quotient = -quotient
    return quotient


def int_remainder(left: int, right: int) -> int:
    """Remainder with the sign of the dividend: -7 % 2 = -1 (Python gives 1)."""
    if right == 0:
        raise VoyageRuntimeError("R403", "'%' by zero")
    return left - right * int_divide(left, right)


def binary(op: str, left: Value, right: Value) -> Value:
    """Apply a binary operator. The type checker has already made the operand types
    match (an int operand of a real operation has been converted to real)."""
    if op == "+":
        return left + right          # numbers, or str concatenation
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if op == "/":
        if _is_int(left) and _is_int(right):
            return int_divide(left, right)
        if right == 0:
            raise VoyageRuntimeError("R402", "division by zero")
        return left / right
    if op == "%":
        return int_remainder(left, right)
    if op == "<":
        return left < right
    if op == ">":
        return left > right
    if op == "<=":
        return left <= right
    if op == ">=":
        return left >= right
    if op == "==":
        return left == right
    if op == "!=":
        return left != right
    if op == "and":
        return left and right
    if op == "or":
        return left or right
    raise ValueError(f"unknown binary operator {op!r}")


def unary(op: str, operand: Value) -> Value:
    if op == "-":
        return -operand
    if op == "not":
        return not operand
    raise ValueError(f"unknown unary operator {op!r}")


def in_range(value: Value, low: Value, high: Value) -> bool:
    """`value in low to high`, both ends inclusive."""
    return low <= value <= high


def format_value(value: Value) -> str:
    """The text `beam` prints for a value: on/off for bit, repr for real (so a real
    always shows a decimal point, 19.0), the plain text for int, chr and str."""
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def cast(target: str, value: Value) -> Value:
    """Apply an explicit or implicit conversion `target(value)` (SPEC section 4).
    An identity cast (chr of a chr, bit of a bit, ...) returns the value unchanged."""
    if target == "chr" and isinstance(value, str):
        return value
    if target == "bit" and isinstance(value, bool):
        return value
    if target == "str":
        return format_value(value)
    if target == "int":
        if isinstance(value, bool):
            return 1 if value else 0
        if isinstance(value, str):
            return ord(value)
        return int(value)            # int() truncates a float toward zero
    if target == "real":
        return float(value)
    if target == "chr":
        if value < 0 or value > MAX_CHAR_CODE:
            raise VoyageRuntimeError("R405", f"chr({value}) is out of range "
                                             f"(codes go from 0 to {MAX_CHAR_CODE})")
        return chr(value)
    if target == "bit":
        return value != 0
    raise ValueError(f"unknown cast target {target!r}")


DEFAULT_VALUES: dict[str, Value] = {"int": 0, "real": 0.0, "chr": "\0", "str": "", "bit": False}
