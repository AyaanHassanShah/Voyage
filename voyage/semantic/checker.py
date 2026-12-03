"""The semantic checker: one pass over the AST for scopes, types, missions and rules.

PDF phase: Phase 4 (symbol tables and scopes, type checking, function arguments and
return types, undeclared/redeclared names, overloading).
Concept: semantic analysis as a syntax-directed traversal with a scoped symbol table
(Dragon Book 6.3 and 6.5); declare-before-use; break/continue validity.

The program is walked once, top to bottom. Global names and missions are collected first
only to tell "undeclared" from "used before its declaration"; they become visible when
their declaration is reached. A mission is entered before its body is checked, so it can
call itself. Every block opens a scope. Each statement is checked by the rules of SPEC
sections 4 to 7 and every violation is reported with its own code; checking continues
after an error. The AST is annotated in place: types, symbols, implicit casts, loop steps.
"""

from voyage.diagnostics import DiagnosticBag
from voyage.parser import ast
from voyage.semantic.declarations import DeclarationChecker
from voyage.semantic.expr_checker import arithmetic_type, int_literal_value
from voyage.semantic.returns import always_lands
from voyage.semantic.symbols import Symbol, SymbolTable
from voyage.semantic.types import (
    BIT, CHR, ERROR, INT, REAL, STR, VOID, VoyType, assignable, equivalent,
)


def _label_literal(label: ast.Expr) -> tuple[VoyType | None, object]:
    """(type, value) of a `hit` label literal, or (None, None) if it is not a literal."""
    number = int_literal_value(label)
    if number is not None:
        return INT, number
    literal_types = {ast.ChrLit: CHR, ast.RealLit: REAL, ast.StrLit: STR, ast.BitLit: BIT}
    for node_type, vtype in literal_types.items():
        if isinstance(label, node_type):
            return vtype, label.value
    return None, None


def _label_text(value: object) -> str:
    if isinstance(value, str):
        return f"`{value}`" if value.isprintable() else f"chr({ord(value)})"
    return str(value)


def _target_text(target: ast.Expr) -> str:
    if isinstance(target, ast.IndexRef):
        return f"an element of '{target.name}'"
    return f"'{target.name}'"


class Checker(DeclarationChecker):
    def __init__(self, diagnostics: DiagnosticBag) -> None:
        super().__init__(diagnostics)
        self.mission: Symbol | None = None   # the mission being checked
        self.loop_depth = 0

    # --- program ------------------------------------------------------------------------

    def check_program(self, program: ast.Program) -> SymbolTable:
        global_scope = self.table.current
        for item in program.items:
            if isinstance(item, (ast.VarDecl, ast.ArrayDecl)):
                self.global_names.add(item.name)
                global_scope.later.setdefault(item.name, item.line)
            elif isinstance(item, ast.Mission):
                self.overload_counts[item.name] = self.overload_counts.get(item.name, 0) + 1
                global_scope.later.setdefault(item.name, item.line)
        first_launch: ast.Launch | None = None
        for item in program.items:
            if isinstance(item, ast.Launch):
                if first_launch is not None:
                    self.error("S341", "a second 'launch' block (the first is on line "
                                       f"{first_launch.line})", item)
                    continue
                first_launch = item
                self._launch(item)
            elif first_launch is not None:
                self.error("S344", "declarations and missions must come before the "
                                   "'launch' block", item)
            elif isinstance(item, ast.Mission):
                self._mission(item)
            else:
                self._statement(item, is_global=True)
        if first_launch is None:
            self.diagnostics.error("S340", "the program has no 'launch' block", 0, 0)
        return self.table

    def _launch(self, launch: ast.Launch) -> None:
        self.unit_names = set()
        self.next_offset = 0   # a new activation record: offsets start again at +0
        self._block(launch.body, "launch", launch.line)

    def _mission(self, mission: ast.Mission) -> None:
        symbol = self._declare_mission(mission)
        mission.symbol = symbol
        self.mission = symbol
        self.unit_names = set()
        self.next_offset = 0   # a new activation record: offsets start again at +0
        self.loop_depth = 0
        # Overloaded missions are told apart by their IR name: "mission add$ii".
        self.table.open(f"mission {symbol.ir_name}", mission.line)
        for param, param_type in zip(mission.params, symbol.params):
            param.symbol = self._declare(param.name, param_type, "parameter", param)
        self._prescan(mission.body)
        self._statements(mission.body)
        self.table.close()
        if symbol.type != VOID and not always_lands(mission.body):
            self.error("S337", f"mission '{mission.name}' returns {symbol.type} but can "
                               "reach 'end' without 'land'", mission)
        self.mission = None

    # --- blocks and statements ----------------------------------------------------------

    def _prescan(self, body: list[ast.Stmt]) -> None:
        """Remember which names this block declares further down (for S304)."""
        for statement in body:
            if isinstance(statement, (ast.VarDecl, ast.ArrayDecl)):
                self.table.current.later.setdefault(statement.name, statement.line)

    def _statements(self, body: list[ast.Stmt]) -> None:
        for statement in body:
            self._statement(statement, is_global=False)

    def _block(self, body: list[ast.Stmt], kind: str, line: int) -> None:
        self.table.open(kind, line)
        self._prescan(body)
        self._statements(body)
        self.table.close()

    def _loop_block(self, body: list[ast.Stmt], kind: str, line: int) -> None:
        self.loop_depth += 1
        self._block(body, kind, line)
        self.loop_depth -= 1

    def _statement(self, s: ast.Stmt, is_global: bool) -> None:
        if isinstance(s, ast.VarDecl):
            self._var_decl(s, is_global)
        elif isinstance(s, ast.ArrayDecl):
            self._array_decl(s, is_global)
        elif isinstance(s, ast.Assign):
            self._assign(s)
        elif isinstance(s, ast.If):
            for number, branch in enumerate(s.branches):
                keyword = "if" if number == 0 else "elif"
                self._condition(branch.cond, keyword)
                self._block(branch.body, keyword, branch.line)
            if s.else_body is not None:
                self._block(s.else_body, "else", s.line)
        elif isinstance(s, ast.WhileLoop):
            self._condition(s.cond, "orbit while")
            self._loop_block(s.body, "orbit while", s.line)
        elif isinstance(s, ast.DoWhile):
            # The condition is outside the body's scope: body declarations are not visible.
            self._loop_block(s.body, "orbit again", s.line)
            self._condition(s.cond, "again while")
        elif isinstance(s, ast.TimesLoop):
            count = self.value(s.count)
            if count not in (INT, ERROR):
                self.error("S353", f"the count of 'orbit ... times' must be an int, not {count}",
                           s.count)
            self._loop_block(s.body, "orbit times", s.line)
        elif isinstance(s, ast.ForLoop):
            self._for_loop(s)
        elif isinstance(s, ast.Aim):
            self._aim(s)
        elif isinstance(s, (ast.Eject, ast.Skip)):
            if self.loop_depth == 0:
                word, code = ("eject", "S354") if isinstance(s, ast.Eject) else ("skip", "S355")
                self.error(code, f"'{word}' can only be used inside a loop", s)
        else:
            self._simple_statement(s)

    def _simple_statement(self, s: ast.Stmt) -> None:
        if isinstance(s, ast.Swap):
            self._swap(s)
        elif isinstance(s, ast.Beam):
            for item in s.items:
                self.value(item)
        elif isinstance(s, ast.Listen):
            target_type = self.check_expr(s.target)
            if target_type.is_array:
                self.error("S317", f"array '{s.target.name}' is used without an index where "
                                   "a single value is needed", s.target)
            self._check_not_loop_variable(s.target, s)
        elif isinstance(s, ast.Land):
            self._land(s)
        elif isinstance(s, ast.CallStmt):
            self.check_call(s.call)   # a result, if any, is discarded

    def _condition(self, cond: ast.Expr, keyword: str) -> None:
        cond_type = self.value(cond)
        if cond_type not in (BIT, ERROR):
            self.error("S313", f"the condition of '{keyword}' must be of type bit, not "
                               f"{cond_type}", cond)

    def _check_not_loop_variable(self, target: ast.Expr, at: ast.Node) -> None:
        symbol = target.symbol
        if symbol is not None and symbol.kind == "loop variable":
            self.error("S352", f"cannot change the loop variable '{symbol.name}' inside its "
                               "loop", at)

    def _assign(self, s: ast.Assign) -> None:
        target_type = self.check_expr(s.target)
        if target_type.is_array:
            self.error("S315", f"cannot assign to the whole array '{s.target.name}'; copy it "
                               "element by element", s)
            self.check_expr(s.value)
            return
        self._check_not_loop_variable(s.target, s)
        value_type = self.value(s.value)
        if ERROR in (target_type, value_type):
            return
        result = value_type
        if s.op != "=":
            result, code = arithmetic_type(s.op[0], target_type, value_type)
            if code == "S314":
                self.error("S314", f"operator '%' needs int operands, not {target_type} and "
                                   f"{value_type}", s)
                return
            if code is not None:
                self.error("S312", f"operator '{s.op}' cannot be applied to {target_type} and "
                                   f"{value_type}", s)
                return
        if not assignable(result, target_type):
            self.error("S310", f"cannot assign {result} to {_target_text(s.target)} of type "
                               f"{target_type}", s)
            return
        s.value = self.coerce(s.value, target_type)

    def _for_loop(self, s: ast.ForLoop) -> None:
        for bound in (s.start, s.stop):
            bound_type = self.value(bound)
            if bound_type not in (INT, ERROR):
                self.error("S356", f"the bounds of 'orbit {s.var} from ... to ...' must be "
                                   f"int, not {bound_type}", bound)
        if s.step is not None:
            step = int_literal_value(s.step)
            if step is None:
                self.error("S351", "the step after 'by' must be an integer literal such as "
                                   "2 or -1", s.step)
            elif step == 0:
                self.error("S350", "the step of 'orbit ... by' cannot be 0", s.step)
            else:
                s.step_value = step
                self.check_expr(s.step)
        self.table.open("orbit from", s.line)
        s.symbol = self._declare(s.var, INT, "loop variable", s)
        self.loop_depth += 1
        self._prescan(s.body)
        self._statements(s.body)
        self.loop_depth -= 1
        self.table.close()

    def _aim(self, s: ast.Aim) -> None:
        subject = self.value(s.subject)
        subject_ok = subject in (INT, CHR)
        if subject != ERROR and not subject_ok:
            self.error("S360", f"'aim' needs an int or chr subject, not {subject}", s.subject)
        if not any(arm.kind == "hit" for arm in s.arms):
            self.error("S365", "'aim' needs at least one 'hit'", s)
        miss_positions = [i for i, arm in enumerate(s.arms) if arm.kind == "miss"]
        for position in miss_positions:
            if position != len(s.arms) - 1 or position != miss_positions[0]:
                self.error("S364", "'miss' must be the last arm and may appear only once",
                           s.arms[position])
        seen: dict[object, int] = {}
        for arm in s.arms:
            for label in arm.labels:
                self._label(label, subject if subject_ok else None, seen)
        for arm in s.arms:
            self._block(arm.body, arm.kind, arm.line)

    def _label(self, label: ast.Expr, subject: VoyType | None, seen: dict[object, int]) -> None:
        label_type, value = _label_literal(label)
        if label_type is None:
            self.error("S362", "a 'hit' label must be a literal such as 3, -1 or `a`", label)
            return
        self.check_expr(label)
        if subject is None:
            return
        if label_type != subject:
            self.error("S361", f"'hit' label of type {label_type} does not match the subject "
                               f"type {subject}", label)
            return
        if value in seen:
            self.error("S363", f"duplicate 'hit' label {_label_text(value)} (first used on "
                               f"line {seen[value]})", label)
            return
        seen[value] = label.line

    def _swap(self, s: ast.Swap) -> None:
        types: list[VoyType | None] = []
        for operand in (s.left, s.right):
            if not isinstance(operand, (ast.NameRef, ast.IndexRef)):
                self.error("S381", "'swap' needs two variables or array elements", operand)
                types.append(None)
                continue
            operand_type = self.check_expr(operand)
            if operand_type.is_array:
                self.error("S381", "'swap' needs two variables or array elements", operand)
                types.append(None)
                continue
            self._check_not_loop_variable(operand, operand)
            types.append(operand_type)
        left, right = types
        if left is None or right is None or ERROR in (left, right):
            return
        if not equivalent(left, right):
            self.error("S380", f"cannot swap {left} with {right}; both sides must have the "
                               "same type", s)

    def _land(self, s: ast.Land) -> None:
        if self.mission is not None:
            result = self.mission.type
            name = self.mission.name
            if result == VOID:
                if s.value is not None:
                    self.error("S335", f"mission '{name}' has no result type, so 'land' "
                                       "cannot have a value; use 'land.'", s)
                    self.value(s.value)
                return
            if s.value is None:
                self.error("S336", f"mission '{name}' returns {result}, so 'land' needs a value",
                           s)
                return
            value_type = self.value(s.value)
            if not assignable(value_type, result):
                self.error("S334", f"'land' value has type {value_type}, but mission '{name}' "
                                   f"returns {result}", s)
            else:
                s.value = self.coerce(s.value, result)
        elif s.value is not None:
            value_type = self.value(s.value)
            if value_type not in (INT, ERROR):
                self.error("S342", "the exit code given to 'land' in 'launch' must be an int, "
                                   f"not {value_type}", s)


def check_program(program: ast.Program, diagnostics: DiagnosticBag) -> SymbolTable:
    """Check a whole program; errors go into `diagnostics`. Returns the symbol table."""
    return Checker(diagnostics).check_program(program)
