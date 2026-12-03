"""Voyage types: the five scalar types, arrays, equivalence, widening and the cast table.

PDF phase: Phase 4 (type checking, type equivalence, type conversion).
Concept: type expressions, name vs structural equivalence (Dragon Book 6.3.1-6.3.2),
widening conversions (6.5.2, figure 6.25); type expressions (Lecture 10).

A type is a scalar name or "array of" a scalar. Scalars use name equivalence: equal only
if they have the same name. Arrays use structural equivalence on the element type only;
the size is not part of the type, so int a[3] and int b[5] both have type int[] and either
can be passed to an `int x[]` parameter. The only implicit conversion is widening int to
real. VOID is the "type" of a call to a mission without a result, and ERROR is given to an
expression that already caused an error, so that one mistake is reported only once.
"""

from dataclasses import dataclass

SCALAR_NAMES = ["int", "real", "chr", "str", "bit"]


@dataclass(frozen=True)
class VoyType:
    name: str               # a scalar name, "void" or "error"
    is_array: bool = False  # True: an array whose elements have scalar type `name`

    def __str__(self) -> str:
        return f"{self.name}[]" if self.is_array else self.name


INT = VoyType("int")
REAL = VoyType("real")
CHR = VoyType("chr")
STR = VoyType("str")
BIT = VoyType("bit")
VOID = VoyType("void")
ERROR = VoyType("error")


def scalar(name: str) -> VoyType:
    if name not in SCALAR_NAMES:
        raise ValueError(f"not a Voyage type: {name}")
    return VoyType(name)


def array_of(element: VoyType) -> VoyType:
    return VoyType(element.name, is_array=True)


def element_type(array: VoyType) -> VoyType:
    return VoyType(array.name)


def is_scalar(t: VoyType) -> bool:
    return t.name in SCALAR_NAMES and not t.is_array


def is_numeric(t: VoyType) -> bool:
    return t == INT or t == REAL


def equivalent(a: VoyType, b: VoyType) -> bool:
    """Name equivalence for scalars; structural (element type only) for arrays. With this
    representation both rules come down to comparing the two fields."""
    return a.name == b.name and a.is_array == b.is_array


def can_widen(source: VoyType, target: VoyType) -> bool:
    return source == INT and target == REAL


def assignable(source: VoyType, target: VoyType) -> bool:
    """Can a value of type `source` be stored where `target` is expected? ERROR is
    compatible with everything so that errors do not cascade."""
    if source == ERROR or target == ERROR:
        return True
    if not is_scalar(source) or not is_scalar(target):
        return False
    return equivalent(source, target) or can_widen(source, target)


# SPEC section 4: which source types each cast accepts. Each type also accepts itself
# (`int(5)`, `real(1.0)`): an identity cast changes nothing (DECISIONS D31).
CAST_SOURCES: dict[str, list[str]] = {
    "int": ["int", "real", "chr", "bit"],
    "real": ["int", "real"],
    "chr": ["int", "chr"],
    "str": ["int", "real", "chr", "str", "bit"],
    "bit": ["int", "bit"],
}


def cast_allowed(target: str, source: VoyType) -> bool:
    return is_scalar(source) and source.name in CAST_SOURCES[target]


def cast_sources_text(target: str) -> str:
    """'real, chr or bit' for the error message of a forbidden cast."""
    names = CAST_SOURCES[target]
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " or " + names[-1]


# Lecture 10 type expressions: basic types and the constructors array(I, T) and D -> R.
TYPE_EXPRESSION_NAMES: dict[str, str] = {
    "int": "integer", "real": "real", "chr": "char", "bit": "boolean", "str": "string",
    "void": "void", "error": "type_error",
}


def type_expression(vtype: VoyType, array_size: int | None = None) -> str:
    """`integer`, `array(0..2, integer)`, or `array(?, integer)` when the size is not
    known (an array parameter)."""
    base = TYPE_EXPRESSION_NAMES[vtype.name]
    if not vtype.is_array:
        return base
    bounds = "?" if array_size is None else f"0..{array_size - 1}"
    return f"array({bounds}, {base})"


def function_type_expression(params: list[VoyType], result: VoyType) -> str:
    """`integer × integer → integer`; `void → integer` for a mission without parameters."""
    domain = " × ".join(type_expression(p) for p in params) or "void"
    return f"{domain} → {type_expression(result)}"
