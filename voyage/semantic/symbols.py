"""Symbols, scopes and the symbol table (a stack of scopes that remembers every scope).

PDF phase: Phase 4 (symbol tables and scope management).
Concept: symbol tables for nested scopes, "chained symbol tables" (Dragon Book 2.7, 6.3);
the symbol-table operations insert, lookup, set and reset (Lecture 10).

A `Scope` maps names to symbols: a hash table (Python dict) per scope, so insert and
lookup take O(1) time on average. The `SymbolTable` keeps a stack of open scopes: `open`
is the lecture's `set` (a new scope begins), `close` its `reset` (the scope ends). A
lookup searches from the innermost scope outward, which implements shadowing; a
declaration only checks the innermost scope ("redeclared in the same scope"). Closed
scopes stay in `all_scopes` so they can be printed after checking, and every operation
is written to `log` in the order the checker performs it. Missions can be overloaded,
so a name maps to a list of symbols.
"""

from dataclasses import dataclass, field, replace

from voyage.semantic.types import INT, VoyType


@dataclass
class Symbol:
    name: str
    kind: str                  # "variable", "parameter", "loop variable", "mission", "builtin"
    type: VoyType              # a variable's type, or a mission's result type (VOID if none)
    level: int                 # nesting depth of the declaring scope (0 = global)
    line: int
    col: int
    params: list[VoyType] = field(default_factory=list)   # missions only
    array_size: int | None = None   # arrays declared with a known size
    ir_name: str = ""          # the unique name used in TAC and target code
    # Lecture 10 entry attributes, filled in when the symbol is entered:
    size: int | None = None    # bytes of storage (None for missions)
    address: int | None = None  # globals: static address; others: offset in the frame
    scope_title: str = ""      # "Global", "Local (mission fact)", "Block (if, line 15)"
    uses: list[int] = field(default_factory=list)   # lines where the name is looked up

    @property
    def is_mission(self) -> bool:
        return self.kind in ("mission", "builtin")

    @property
    def is_global(self) -> bool:
        return self.level == 0

    def signature(self) -> str:
        """`add(int, int) -> int` for missions."""
        text = f"{self.name}({', '.join(str(p) for p in self.params)})"
        if self.type.name != "void":
            text += f" -> {self.type}"
        return text


@dataclass
class Scope:
    number: int
    kind: str                  # "global", "mission add", "launch", "if", "orbit from", ...
    level: int
    parent: int | None
    line: int
    symbols: dict[str, list[Symbol]] = field(default_factory=dict)
    # Names declared further down in this block, with their line: used to tell
    # "used before its declaration" (S304) from "undeclared" (S303).
    later: dict[str, int] = field(default_factory=dict)

    @property
    def title(self) -> str:
        """The scope as the symbol table prints it: Global, Local (...), Block (...)."""
        if self.kind == "global":
            return "Global"
        if self.kind == "launch" or self.kind.startswith("mission "):
            return f"Local ({self.kind})"
        shown = "orbit for" if self.kind == "orbit from" else self.kind
        return f"Block ({shown}, line {self.line})"


@dataclass(frozen=True)
class Operation:
    """One logged symbol-table operation (Lecture 10: insert, lookup, set, reset)."""

    kind: str                  # "set", "reset", "insert" or "lookup"
    name: str                  # the name inserted or looked up ("" for set and reset)
    scope: int | None          # set/reset/insert: that scope; lookup: where it was found
    title: str = ""            # set: the scope's title


SIZE_BUILTIN = Symbol("size", "builtin", INT, 0, 0, 0, ir_name="size", scope_title="Global")


class SymbolTable:
    def __init__(self) -> None:
        self.all_scopes: list[Scope] = []
        self._stack: list[Scope] = []
        self.log: list[Operation] = []
        self.open("global", 0)
        # A fresh copy per table, so usage lines never leak between compilations.
        self.current.symbols["size"] = [replace(SIZE_BUILTIN, uses=[])]
        self.log.append(Operation("insert", "size (built-in)", 0))

    @property
    def current(self) -> Scope:
        return self._stack[-1]

    @property
    def level(self) -> int:
        return self.current.level

    def open(self, kind: str, line: int) -> Scope:
        """The lecture's `set`: a new scope begins."""
        parent = self._stack[-1].number if self._stack else None
        scope = Scope(len(self.all_scopes), kind, len(self._stack), parent, line)
        self.all_scopes.append(scope)
        self._stack.append(scope)
        self.log.append(Operation("set", "", scope.number, scope.title))
        return scope

    def close(self) -> None:
        """The lecture's `reset`: the innermost scope ends."""
        scope = self._stack.pop()
        self.log.append(Operation("reset", "", scope.number))

    def lookup(self, name: str) -> list[Symbol] | None:
        """The symbols of the innermost visible declaration of `name`, or None."""
        for scope in reversed(self._stack):
            if name in scope.symbols:
                self.log.append(Operation("lookup", name, scope.number))
                return scope.symbols[name]
        self.log.append(Operation("lookup", name, None))
        return None

    def lookup_local(self, name: str) -> list[Symbol] | None:
        return self.current.symbols.get(name)

    def declared_later(self, name: str) -> int | None:
        """The line of a declaration of `name` further down in an open block, if any."""
        for scope in reversed(self._stack):
            if name in scope.later:
                return scope.later[name]
        return None

    def add(self, symbol: Symbol) -> None:
        """The lecture's `insert`: enter a symbol into the innermost scope (the checker
        has already reported any redeclaration)."""
        symbol.scope_title = self.current.title
        self.current.symbols.setdefault(symbol.name, []).append(symbol)
        self.current.later.pop(symbol.name, None)
        self.log.append(Operation("insert", symbol.name, self.current.number))

    @staticmethod
    def note_use(symbol: Symbol, line: int) -> None:
        """Record a line where the symbol is used (read, written or called)."""
        if line > 0 and line not in symbol.uses:
            symbol.uses.append(line)

    def format(self) -> list[str]:
        """The `--symbols-detail` listing: every scope in creation order, by level."""
        lines: list[str] = []
        for scope in self.all_scopes:
            indent = "  " * scope.level
            where = f"line {scope.line}" if scope.line > 0 else "whole program"
            parent = "" if scope.parent is None else f", inside scope {scope.parent}"
            lines.append(f"{indent}scope {scope.number}: {scope.kind} "
                         f"(level {scope.level}{parent}, {where})")
            entries = [s for symbols in scope.symbols.values() for s in symbols]
            if not entries:
                lines.append(f"{indent}  (no names)")
            for symbol in entries:
                lines.append(f"{indent}  {_describe(symbol)}")
        return lines


def _describe(symbol: Symbol) -> str:
    if symbol.kind == "builtin":
        return "size(any[]) -> int  builtin"
    if symbol.kind == "mission":
        return f"{symbol.signature()}  mission  line {symbol.line}  ir {symbol.ir_name}"
    text = f"{symbol.name}: {symbol.type}"
    if symbol.array_size is not None:
        text += f" size {symbol.array_size}"
    return f"{text}  {symbol.kind}  line {symbol.line}  ir {symbol.ir_name}"
