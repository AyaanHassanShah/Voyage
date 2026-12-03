"""AST node classes for Voyage.

PDF phase: Phase 4 (abstract syntax trees), built by the parser of Phase 3.
Concept: abstract syntax tree; a node per construct, children are its operands
(Dragon Book 2.5.1 and 5.3.1, "construction of syntax trees").

The parser's semantic actions create these nodes bottom-up. Unlike a parse tree, the
AST keeps only what later phases need: no parentheses, no terminators, no chain
nonterminals such as `add_expr -> mul_expr`. Every node records the line and column of
the token that best identifies it (the operator of a binary expression, the keyword of
a statement), so later phases can point at the right place in error messages.
"""

from dataclasses import dataclass, field


@dataclass
class Node:
    line: int
    col: int


# --- expressions ----------------------------------------------------------------------

@dataclass
class Expr(Node):
    # The Voyage type of the expression, filled in by the semantic checker (Stage 4).
    # kw_only keeps it out of the positional constructor arguments of every subclass.
    vtype: object = field(default=None, kw_only=True, compare=False)


@dataclass
class IntLit(Expr):
    value: int


@dataclass
class RealLit(Expr):
    value: float


@dataclass
class StrLit(Expr):
    value: str


@dataclass
class ChrLit(Expr):
    value: str


@dataclass
class BitLit(Expr):
    value: bool


@dataclass
class NameRef(Expr):
    """A variable used by name: `x`."""
    name: str
    symbol: object = field(default=None, kw_only=True, compare=False)   # set by the checker


@dataclass
class IndexRef(Expr):
    """An array element: `a[i]`."""
    name: str
    index: Expr
    symbol: object = field(default=None, kw_only=True, compare=False)


@dataclass
class Call(Expr):
    """A mission call: `f(1, x)` (also `size(a)`)."""
    name: str
    args: list[Expr]
    symbol: object = field(default=None, kw_only=True, compare=False)   # the chosen overload


@dataclass
class Cast(Expr):
    """A conversion `real(x)`. `type_name` is the target type. The checker inserts
    implicit ones (implicit=True) where an int is widened to real."""
    type_name: str
    operand: Expr
    implicit: bool = field(default=False, kw_only=True)


@dataclass
class Unary(Expr):
    """`-x` or `not b`."""
    op: str
    operand: Expr


@dataclass
class Binary(Expr):
    """Arithmetic, comparison and logical operators: `a + b`, `a < b`, `a and b`."""
    op: str
    left: Expr
    right: Expr


@dataclass
class InRange(Expr):
    """The range test `value in low to high` (both ends inclusive)."""
    value: Expr
    low: Expr
    high: Expr


@dataclass
class ArrayLit(Expr):
    """An array initializer `[1, 2, 3]` (only allowed in declarations)."""
    elements: list[Expr]


# --- statements -----------------------------------------------------------------------

@dataclass
class Stmt(Node):
    pass


@dataclass
class VarDecl(Stmt):
    """`int x.` or `int x = 5.`"""
    type_name: str
    name: str
    init: Expr | None
    symbol: object = field(default=None, kw_only=True, compare=False)   # set by the checker


@dataclass
class ArrayDecl(Stmt):
    """`int a[5].`, `int a[3] = [1, 2, 3].` or `int a[] = [7, 8].` (size None)."""
    type_name: str
    name: str
    size: Expr | None
    init: Expr | None
    symbol: object = field(default=None, kw_only=True, compare=False)


@dataclass
class Assign(Stmt):
    """`x = e.` or a compound assignment such as `x += e.`; `op` is the operator text."""
    target: Expr
    op: str
    value: Expr


@dataclass
class CondBranch(Node):
    """One `if` or `elif` branch: its condition and its statements."""
    cond: Expr
    body: list[Stmt]


@dataclass
class If(Stmt):
    """`if ... elif ... else ... end`: the branches in order, then the optional else."""
    branches: list[CondBranch]
    else_body: list[Stmt] | None


@dataclass
class WhileLoop(Stmt):
    cond: Expr
    body: list[Stmt]


@dataclass
class ForLoop(Stmt):
    """`orbit var from start to stop by step ... end`; step None means the default 1."""
    var: str
    start: Expr
    stop: Expr
    step: Expr | None
    body: list[Stmt]
    symbol: object = field(default=None, kw_only=True, compare=False)   # the loop variable
    step_value: int = field(default=1, kw_only=True, compare=False)     # set by the checker


@dataclass
class TimesLoop(Stmt):
    count: Expr
    body: list[Stmt]


@dataclass
class DoWhile(Stmt):
    body: list[Stmt]
    cond: Expr


@dataclass
class AimArm(Node):
    """A `hit` (with its labels) or a `miss` (no labels) and its statements."""
    kind: str            # "hit" or "miss"
    labels: list[Expr]
    body: list[Stmt]


@dataclass
class Aim(Stmt):
    subject: Expr
    arms: list[AimArm]


@dataclass
class Eject(Stmt):
    pass


@dataclass
class Skip(Stmt):
    pass


@dataclass
class Swap(Stmt):
    left: Expr
    right: Expr


@dataclass
class Beam(Stmt):
    items: list[Expr]


@dataclass
class Listen(Stmt):
    target: Expr


@dataclass
class Land(Stmt):
    """`land e.` or a bare `land.` (value None)."""
    value: Expr | None


@dataclass
class CallStmt(Stmt):
    """A mission call used as a statement: `greet('crew').`"""
    call: Call


# --- program structure ----------------------------------------------------------------

@dataclass
class Param(Node):
    type_name: str
    name: str
    is_array: bool
    symbol: object = field(default=None, kw_only=True, compare=False)   # set by the checker


@dataclass
class Mission(Node):
    """A mission (function). `result_type` is None for a mission without a result."""
    name: str
    result_type: str | None
    params: list[Param]
    body: list[Stmt]
    symbol: object = field(default=None, kw_only=True, compare=False)   # set by the checker


@dataclass
class Launch(Node):
    body: list[Stmt]


@dataclass
class Program(Node):
    """Top-level items in source order: declarations, missions and `launch` blocks.
    The parser accepts any number of `launch` blocks so the checker can report a
    missing or duplicate one."""
    items: list[Node]
