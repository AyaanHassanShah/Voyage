"""The symbol table in the Lecture 10 format (`--symbols`) and its operations log.

PDF phase: Phase 4 (symbol tables and scope management).
Concept: symbol-table entries with their attributes (Name, Type, Size, Dimension, Line
of declaration, Line of usage, Address) and the operations insert, lookup, set, reset
(Lecture 10, "Symbol Table Entries" and "Operations on Symbol Table").

One pipe table per scope, columns padded to equal width:
  Name | Type | Type expression | Size | Dimension | Scope | Address |
  Line of declaration | Lines of usage | IR name
Globals have static addresses (1000, 1004, ...); parameters and locals have offsets in
their mission's activation record (+0, +4, ...). `--symbols --log` adds the numbered
operations in the order the checker performed them.
"""

from voyage.semantic.symbols import Operation, Scope, Symbol, SymbolTable
from voyage.semantic.types import function_type_expression, type_expression

COLUMNS = ["Name", "Type", "Type expression", "Size", "Dimension", "Scope", "Address",
           "Line of declaration", "Lines of usage", "IR name"]
NONE = "–"   # an en dash: "does not apply", as in the lecture's tables
SIZE_TYPE_EXPRESSION = "array(?, any) → integer"


def _type_text(symbol: Symbol) -> str:
    if symbol.is_mission:
        return "mission"
    if symbol.type.is_array and symbol.array_size is not None:
        return f"{symbol.type.name}[{symbol.array_size}]"
    return str(symbol.type)


def _type_expression_text(symbol: Symbol) -> str:
    if symbol.kind == "builtin":
        return SIZE_TYPE_EXPRESSION
    if symbol.is_mission:
        return function_type_expression(symbol.params, symbol.type)
    return type_expression(symbol.type, symbol.array_size)


def _size_text(size: int | None) -> str:
    if size is None:
        return NONE
    return "1 byte" if size == 1 else f"{size} bytes"


def _address_text(symbol: Symbol) -> str:
    if symbol.address is None:
        return NONE
    if symbol.is_global:
        return str(symbol.address)
    return f"+{symbol.address}"


def entry_fields(symbol: Symbol) -> dict[str, str]:
    """The ten attributes of one entry, as printed."""
    dimension = NONE if symbol.is_mission else ("1" if symbol.type.is_array else "0")
    uses = ", ".join(str(line) for line in sorted(symbol.uses)) or NONE
    return {
        "Name": symbol.name,
        "Type": _type_text(symbol),
        "Type expression": _type_expression_text(symbol),
        "Size": _size_text(symbol.size),
        "Dimension": dimension,
        "Scope": symbol.scope_title,
        "Address": _address_text(symbol),
        "Line of declaration": str(symbol.line) if symbol.line > 0 else NONE,
        "Lines of usage": uses,
        "IR name": symbol.ir_name,
    }


def pipe_table(headers: list[str], rows: list[list[str]]) -> list[str]:
    """`| a | b |` rows with every column padded to its widest cell."""
    widths = [max(len(row[i]) for row in [headers] + rows) for i in range(len(headers))]
    return ["| " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)) + " |"
            for row in [headers] + rows]


def scope_entries(scope: Scope) -> list[Symbol]:
    return [symbol for symbols in scope.symbols.values() for symbol in symbols]


def format_symbol_tables(table: SymbolTable) -> list[str]:
    """`--symbols`: `Scope N: title`, then that scope's table; scopes in creation order."""
    lines: list[str] = []
    for scope in table.all_scopes:
        if lines:
            lines.append("")
        lines.append(f"Scope {scope.number}: {scope.title}")
        entries = scope_entries(scope)
        if not entries:
            lines.append("(no names)")
            continue
        rows = [list(entry_fields(symbol).values()) for symbol in entries]
        lines += pipe_table(COLUMNS, rows)
    return lines


def operation_text(operation: Operation) -> str:
    """`set      scope 1 (Local (mission add))`, `insert   a               → scope 1`."""
    if operation.kind == "set":
        return f"{'set':<9}scope {operation.scope} ({operation.title})"
    if operation.kind == "reset":
        return f"{'reset':<9}scope {operation.scope}"
    if operation.kind == "insert":
        return f"{'insert':<9}{operation.name:<15} → scope {operation.scope}"
    found = "not found" if operation.scope is None else f"found in scope {operation.scope}"
    return f"{'lookup':<9}{operation.name:<15} → {found}"


def format_operations(table: SymbolTable) -> list[str]:
    """The numbered operations log (`--symbols --log`)."""
    width = len(str(len(table.log)))   # right-align the numbers so the columns line up
    return [f"{number:>{width}}. {operation_text(op)}"
            for number, op in enumerate(table.log, start=1)]
