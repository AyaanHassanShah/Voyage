"""Checking of declarations: variables, arrays, missions and their symbols.

PDF phase: Phase 4 (symbol tables, redeclared variables, overloading, type checking of
initializers).
Concept: processing declarations into symbol-table entries (Dragon Book 6.3); storage
names for nested scopes; name mangling for overloaded functions.

A declaration is checked (initializer type, array size rules, constant global
initializers) and then entered into the innermost scope, after making sure the name is
not already declared there and is not the built-in `size`. Every variable gets a unique
`ir_name` inside its mission or launch block (`x`, `x.2`, ...) so that later phases need
no scopes, and overloaded missions get mangled names such as `add$ii` and `add$rr`.
"""

from voyage.diagnostics import DiagnosticBag
from voyage.ir.tac import WIDTHS
from voyage.parser import ast
from voyage.semantic.expr_checker import ExpressionChecker, int_literal_value
from voyage.semantic.symbols import Symbol
from voyage.semantic.types import VOID, VoyType, array_of, assignable, equivalent, scalar

TYPE_CODES = {"int": "i", "real": "r", "chr": "c", "str": "s", "bit": "b"}

# Lecture 10 addresses: globals get static addresses from here on, in declaration order.
FIRST_GLOBAL_ADDRESS = 1000
# An array parameter (`int a[]`) holds a reference to the caller's array (D47).
REFERENCE_SIZE = 8


def storage_size(vtype: VoyType, array_size: int | None) -> int:
    """Bytes of storage, with the widths the TAC uses (int 4, real 8, chr 1, bit 1, str 8);
    an array takes count x element width."""
    width = WIDTHS[vtype.name]
    if not vtype.is_array:
        return width
    if array_size is None:
        return REFERENCE_SIZE
    return array_size * width


def mangle(name: str, params: list[VoyType], overloaded: bool) -> str:
    """Internal name of a mission: `add$ii`, `add$rr`; arrays use capitals (`total$I`).
    Only overloaded missions are mangled, so most TAC keeps the source names."""
    if not overloaded:
        return name
    codes = "".join(TYPE_CODES[p.name].upper() if p.is_array else TYPE_CODES[p.name]
                    for p in params)
    return f"{name}${codes}"


def is_constant(expr: ast.Expr) -> bool:
    """Literals combined by operators (casts included): allowed as global initializers."""
    if isinstance(expr, (ast.IntLit, ast.RealLit, ast.StrLit, ast.ChrLit, ast.BitLit)):
        return True
    if isinstance(expr, (ast.Unary, ast.Cast)):
        return is_constant(expr.operand)
    if isinstance(expr, ast.Binary):
        return is_constant(expr.left) and is_constant(expr.right)
    if isinstance(expr, ast.InRange):
        return is_constant(expr.value) and is_constant(expr.low) and is_constant(expr.high)
    return False


class DeclarationChecker(ExpressionChecker):
    """Declaration rules; `Checker` adds statements and the program structure."""

    def __init__(self, diagnostics: DiagnosticBag) -> None:
        super().__init__(diagnostics)
        self.global_names: set[str] = set()
        self.overload_counts: dict[str, int] = {}
        self.unit_names: set[str] = set()    # IR names used in the current mission/launch
        self.next_global_address = FIRST_GLOBAL_ADDRESS
        self.next_offset = 0                 # next free offset in the current frame

    def _ir_name(self, name: str) -> str:
        """A name unique within the current mission or launch block (and never equal to a
        global's name): `x`, or `x.2` for a second variable called x."""
        if self.table.level == 0:
            return name
        candidate = name
        number = 2
        while candidate in self.unit_names or candidate in self.global_names:
            candidate = f"{name}.{number}"
            number += 1
        self.unit_names.add(candidate)
        return candidate

    def _declare(self, name: str, vtype: VoyType, kind: str, node: ast.Node,
                 array_size: int | None = None) -> Symbol:
        symbol = Symbol(name, kind, vtype, self.table.level, node.line, node.col,
                        array_size=array_size)
        if name == "size":
            self.error("S302", "'size' is the built-in array-length mission and cannot be "
                               "declared again", node)
            return symbol
        existing = self.table.lookup_local(name)
        if existing is not None:
            self.error("S301", f"'{name}' is already declared in this scope "
                               f"(line {existing[0].line})", node)
            return symbol
        symbol.ir_name = self._ir_name(name)
        self.table.add(symbol)
        self._allocate(symbol)
        return symbol

    def _allocate(self, symbol: Symbol) -> None:
        """Size and address of a variable: globals get the next static address (1000,
        1004, ...); parameters and locals the next offset in their mission's activation
        record (+0, +4, ...), also for loop variables and inner blocks."""
        symbol.size = storage_size(symbol.type, symbol.array_size)
        if self.table.level == 0:
            symbol.address = self.next_global_address
            self.next_global_address += symbol.size
        else:
            symbol.address = self.next_offset
            self.next_offset += symbol.size

    def _declare_mission(self, mission: ast.Mission) -> Symbol:
        params = [array_of(scalar(p.type_name)) if p.is_array else scalar(p.type_name)
                  for p in mission.params]
        result = VOID if mission.result_type is None else scalar(mission.result_type)
        overloaded = self.overload_counts.get(mission.name, 0) > 1
        symbol = Symbol(mission.name, "mission", result, 0, mission.line, mission.col,
                        params=params, ir_name=mangle(mission.name, params, overloaded))
        if mission.name == "size":
            self.error("S302", "'size' is the built-in array-length mission and cannot be "
                               "declared again", mission)
            return symbol
        existing = self.table.lookup_local(mission.name)
        if existing is not None and not existing[0].is_mission:
            self.error("S301", f"'{mission.name}' is already declared in this scope "
                               f"(line {existing[0].line})", mission)
            return symbol
        for other in existing or []:
            same_params = len(other.params) == len(params) and all(
                equivalent(a, b) for a, b in zip(other.params, params))
            if not same_params:
                continue
            shown = f"{mission.name}({', '.join(str(p) for p in params)})"
            if other.type != result:
                self.error("S333", f"mission '{shown}' differs from the one on line "
                                   f"{other.line} only in its result type", mission)
            else:
                self.error("S301", f"mission '{shown}' is already declared "
                                   f"(line {other.line})", mission)
            return symbol
        self.table.add(symbol)
        return symbol

    def _var_decl(self, decl: ast.VarDecl, is_global: bool) -> None:
        vtype = scalar(decl.type_name)
        init = decl.init
        if isinstance(init, ast.ArrayLit):
            self.error("S311", f"'{decl.name}' is not an array, so it cannot be initialized "
                               "with a list", init)
        elif init is not None:
            init_type = self.value(init)
            if not assignable(init_type, vtype):
                self.error("S311", f"cannot initialize '{decl.name}' of type {vtype} with a "
                                   f"value of type {init_type}", init)
            else:
                decl.init = self.coerce(init, vtype)
            if is_global and not is_constant(init):
                self.error("S343", f"the initializer of global '{decl.name}' must be a "
                                   "constant expression (literals and operators only)", init)
        decl.symbol = self._declare(decl.name, vtype, "variable", decl)

    def _array_decl(self, decl: ast.ArrayDecl, is_global: bool) -> None:
        element = scalar(decl.type_name)
        size = None
        if decl.size is not None:
            size = int_literal_value(decl.size)
            if size is None or size <= 0:
                self.error("S370", "the size of an array must be a positive int literal",
                           decl.size)
                size = None
        init = decl.init
        if init is None:
            if decl.size is None:
                self.error("S372", f"array '{decl.name}' needs a size or an initializer list",
                           decl)
        elif isinstance(init, ast.ArrayLit):
            self._array_elements(decl, init, element, is_global)
            count = len(init.elements)
            if decl.size is None:
                if count == 0:
                    self.error("S370", "an array needs at least one element: give a size "
                                       "or a non-empty list", init)
                else:
                    size = count
            elif size is not None and count > size:
                self.error("S371", f"the initializer of '{decl.name}' has {count} values, "
                                   f"but the array holds only {size}", init)
        else:
            self.error("S311", f"array '{decl.name}' must be initialized with a list such as "
                               "[1, 2]", init)
        decl.symbol = self._declare(decl.name, array_of(element), "variable", decl,
                                    array_size=size)

    def _array_elements(self, decl: ast.ArrayDecl, init: ast.ArrayLit, element: VoyType,
                        is_global: bool) -> None:
        init.vtype = array_of(element)
        for index, item in enumerate(init.elements):
            item_type = self.value(item)
            if not assignable(item_type, element):
                self.error("S311", f"element {index + 1} of the initializer of "
                                   f"'{decl.name}' has type {item_type}, but the array holds "
                                   f"{element}", item)
            else:
                init.elements[index] = self.coerce(item, element)
            if is_global and not is_constant(item):
                self.error("S343", f"the initializer of global '{decl.name}' must be a "
                                   "constant expression (literals and operators only)", item)
