"""TAC generation for declarations, statements, missions and the whole program.

PDF phase: Phase 5 (variable declarations, IF-ELSE and nested conditions, SWITCH-CASE,
FOR, WHILE and DO-WHILE loops, function definitions and calls, array operations).
Concept: the syntax-directed translation of control flow with E.true, E.false, S.begin
and S.next (Lecture 12; Dragon Book 6.6 and 6.7) and the switch layout with a test block
at the end (Lecture 11; Dragon Book 6.8).

Every statement follows the lecture's rules; for example `S -> while E do S1`:
S.begin = newlabel(), E.true = newlabel(), E.false = S.next, S1.next = S.begin and
S.code = S.begin: || E.code || E.true: || S1.code || goto S.begin, with S.next placed
right after. Loops push (S.next, continue point) so `eject` jumps to S.next and `skip`
to the continue point. Every declaration allocates storage (`alloc`); one without an
initializer stores the type's default (a copy marked "default", hidden in the lecture
listing). Missions and `launch` become functions; globals the global initialization.
"""

from voyage import ops
from voyage.ir.gen_expr import ControlRecord, ExpressionGenerator, label_constant, variable
from voyage.ir.tac import WIDTHS, Operand, TACFunction, TACProgram, const, function, type_operand
from voyage.parser import ast
from voyage.parser.ast_printer import expression_text, statement_text


class TACGenerator(ExpressionGenerator):
    def __init__(self) -> None:
        super().__init__()
        self.loops: list[tuple[Operand, Operand]] = []   # (S.next, continue point)

    # --- program and functions ----------------------------------------------------------

    def generate(self, program: ast.Program) -> TACProgram:
        self.start_function()
        for item in program.items:
            if isinstance(item, (ast.VarDecl, ast.ArrayDecl)):
                self.statement(item)
        global_quads = self.quads
        functions = []
        for item in program.items:
            if isinstance(item, ast.Mission):
                params = [variable(param.symbol) for param in item.params]
                functions.append(self.function(item.symbol.ir_name, params, item.body))
            elif isinstance(item, ast.Launch):
                functions.append(self.function("launch", [], item.body))
        return TACProgram(global_quads, functions)

    def function(self, name: str, params: list[Operand], body: list[ast.Stmt]) -> TACFunction:
        self.start_function()
        self.emit("begin", function(name))
        self.statements(body)
        if not self.quads or self.quads[-1].op != "return":
            self.emit("return")   # falling off the end returns (exit code 0 for launch)
        self.emit("end", function(name))
        return TACFunction(name, params, self.quads)

    def statements(self, body: list[ast.Stmt]) -> None:
        for statement in body:
            self.statement(statement)

    def statement(self, s: ast.Stmt) -> None:
        self.statement_count += 1
        saved = (self.current_stmt, self.current_outer)
        self.current_outer = self.current_stmt       # the statement that contains s
        self.current_stmt = self.statement_count     # every quad emitted now belongs to s
        start = len(self.quads)
        self._statement(s)
        self.mark_source(start, statement_text(s))
        self.current_stmt, self.current_outer = saved

    def mark_source(self, start: int, text: str) -> None:
        """Remember the statement's text on its first instruction (for the `%` comments
        of the target code); a statement that produced nothing has no first instruction."""
        if start < len(self.quads) and not self.quads[start].source:
            self.quads[start].source = text

    def _statement(self, s: ast.Stmt) -> None:
        if isinstance(s, ast.VarDecl):
            self.var_decl(s)
        elif isinstance(s, ast.ArrayDecl):
            self.array_decl(s)
        elif isinstance(s, ast.Assign):
            self.assign(s)
        elif isinstance(s, ast.If):
            self.if_statement(s)
        elif isinstance(s, ast.WhileLoop):
            self.while_loop(s)
        elif isinstance(s, ast.DoWhile):
            self.do_while(s)
        elif isinstance(s, ast.ForLoop):
            self.for_loop(s)
        elif isinstance(s, ast.TimesLoop):
            self.times_loop(s)
        elif isinstance(s, ast.Aim):
            self.aim(s)
        else:
            self.simple_statement(s)

    def simple_statement(self, s: ast.Stmt) -> None:
        if isinstance(s, ast.Eject):
            self.emit("goto", result=self.loops[-1][0])    # to the loop's S.next
        elif isinstance(s, ast.Skip):
            self.emit("goto", result=self.loops[-1][1])    # to the loop's continue point
        elif isinstance(s, ast.Swap):
            self.swap(s)
        elif isinstance(s, ast.Beam):
            values = [self.value_of(item) for item in s.items]   # evaluate all, then print
            for value in values:
                self.emit("print", value, node=s)
            self.emit("println", node=s)
        elif isinstance(s, ast.Listen):
            self.listen(s)
        elif isinstance(s, ast.Land):
            value = None if s.value is None else self.value_of(s.value)
            self.emit("return", value, node=s)
        elif isinstance(s, ast.CallStmt):
            self.call(s.call, want_result=False)
        else:
            raise TypeError(f"no TAC for {type(s).__name__}")

    def record(self, heading: str, attributes: list[str], start: int) -> None:
        """Remember a control statement's attributes and code, for --sdt."""
        self.controls.append(ControlRecord(heading, attributes, start, len(self.quads)))

    # --- declarations and assignments -----------------------------------------------------

    def var_decl(self, d: ast.VarDecl) -> None:
        target = variable(d.symbol)
        self.emit("alloc", type_operand(d.type_name), result=target, node=d)
        if d.init is None:
            self.emit("copy", const(ops.DEFAULT_VALUES[d.type_name], d.type_name), result=target)
            self.quads[-1].note = "default"
        else:
            self.into(d.init, target)

    def array_decl(self, d: ast.ArrayDecl) -> None:
        target = variable(d.symbol)
        size = d.symbol.array_size
        width = WIDTHS[d.type_name]
        self.emit("alloc", type_operand(d.type_name, size), const(size * width, "int"),
                  target, d)   # every element starts with the type's default value
        if isinstance(d.init, ast.ArrayLit):
            for index, element in enumerate(d.init.elements):
                value = self.value_of(element)
                self.emit("store", const(index * width, "int"), value, target, d)

    def assign(self, s: ast.Assign) -> None:
        if isinstance(s.target, ast.NameRef):
            target = variable(s.target.symbol)
            if s.op == "=":
                self.into(s.value, target)
            else:
                # x += e  is  x = x + e:  T = x + E.place ; x = T
                value = self.value_of(s.value)
                result = self.new_temp()
                self.emit(s.op[0], target, value, result, s)
                self.quads[-1].type_name = s.target.vtype.name
                self.emit("copy", result, result=target)
            return
        array, offset = self.element(s.target)
        if s.op == "=":
            value = self.value_of(s.value)
        else:
            old = self.new_temp()
            self.emit("load", array, offset, old, s.target)
            operand = self.value_of(s.value)
            value = self.new_temp()
            self.emit(s.op[0], old, operand, value, s)
        self.emit("store", offset, value, array, s)

    def _location(self, expr: ast.Expr) -> tuple[Operand, Operand | None]:
        """(variable, None) for a name; (array, offset) for an element."""
        if isinstance(expr, ast.NameRef):
            return variable(expr.symbol), None
        return self.element(expr)

    def swap(self, s: ast.Swap) -> None:
        # T1 = left; T2 = right; left = T2; right = T1
        places = [self._location(s.left), self._location(s.right)]
        values = []
        for place, offset in places:
            value = self.new_temp()
            if offset is None:
                self.emit("copy", place, result=value)
            else:
                self.emit("load", place, offset, value, s)
            values.append(value)
        for (place, offset), value in zip(places, reversed(values)):
            if offset is None:
                self.emit("copy", value, result=place)
            else:
                self.emit("store", offset, value, place, s)

    def listen(self, s: ast.Listen) -> None:
        kind = type_operand(s.target.vtype.name)
        if isinstance(s.target, ast.NameRef):
            self.emit("read", kind, result=variable(s.target.symbol), node=s)
            return
        array, offset = self.element(s.target)
        value = self.new_temp()
        self.emit("read", kind, result=value, node=s)
        self.emit("store", offset, value, array, s)

    # --- control flow (Lecture 12) --------------------------------------------------------

    def if_statement(self, s: ast.If) -> None:
        """S -> if E then S1 [else S2]: E.true = newlabel(); E.false = newlabel() (or
        S.next without else); S.code = E.code || E.true: || S1.code || goto S.next ||
        E.false: || S2.code. An elif chain is an if inside the else part."""
        has_else = len(s.branches) > 1 or s.else_body is not None
        true_label = self.new_label()
        false_label = self.new_label() if has_else else None
        next_label = self.new_label()
        self._branch(s.branches, s.else_body, true_label, false_label, next_label, "if")
        self.place_label(next_label)

    def _branch(self, branches: list[ast.CondBranch], else_body: list[ast.Stmt] | None,
                true_label: Operand, false_label: Operand | None, next_label: Operand,
                keyword: str) -> None:
        start = len(self.quads)
        first = branches[0]
        # S.next is named once: as E.false when there is no else part.
        if false_label is None:
            attributes = [f"E.true = {true_label.text}", f"E.false = S.next = {next_label.text}"]
        else:
            attributes = [f"E.true = {true_label.text}", f"E.false = {false_label.text}",
                          f"S.next = {next_label.text}"]
        self.cond(first.cond, true_label, false_label or next_label)
        self.place_label(true_label)
        self.statements(first.body)
        if false_label is not None:
            self.emit("goto", result=next_label)
            self.place_label(false_label)
            if len(branches) > 1:
                more = len(branches) > 2 or else_body is not None
                inner_true = self.new_label()
                inner_false = self.new_label() if more else None
                elif_start = len(self.quads)
                self._branch(branches[1:], else_body, inner_true, inner_false, next_label,
                             "elif")
                self.mark_source(elif_start, f"elif ({expression_text(branches[1].cond)})")
            else:
                self.statements(else_body)
        self.record(f"{keyword} (line {first.line})", attributes, start)

    def _loop_body(self, body: list[ast.Stmt], next_label: Operand, continue_label: Operand) -> None:
        self.loops.append((next_label, continue_label))
        self.statements(body)
        self.loops.pop()

    def while_loop(self, s: ast.WhileLoop) -> None:
        """S.begin = newlabel(); E.true = newlabel(); E.false = S.next; S1.next = S.begin;
        S.code = S.begin: || E.code || E.true: || S1.code || goto S.begin."""
        start = len(self.quads)
        begin = self.new_label()
        true_label = self.new_label()
        next_label = self.new_label()
        self.place_label(begin)
        self.cond(s.cond, true_label, next_label)
        self.place_label(true_label)
        self._loop_body(s.body, next_label, begin)
        self.emit("goto", result=begin)
        self.place_label(next_label)
        self.record(f"orbit while (line {s.line})",
                    [f"S.begin = {begin.text}", f"E.true = {true_label.text}",
                     f"E.false = S.next = {next_label.text}", f"S1.next = S.begin = {begin.text}"],
                    start)

    def do_while(self, s: ast.DoWhile) -> None:
        """S.begin = newlabel(); S1.next = newlabel() (the test); E.true = S.begin;
        E.false = S.next; S.code = S.begin: || S1.code || S1.next: || E.code."""
        start = len(self.quads)
        begin = self.new_label()
        test = self.new_label()
        next_label = self.new_label()
        self.place_label(begin)
        self._loop_body(s.body, next_label, test)
        self.place_label(test)
        test_start = len(self.quads)
        self.cond(s.cond, begin, next_label)
        # The body start is marked `do` (statement_text); the test `while (c)`.
        self.mark_source(test_start, f"while ({expression_text(s.cond)})")
        self.place_label(next_label)
        self.record(f"orbit ... again while (line {s.line})",
                    [f"S.begin = {begin.text}", f"S1.next = {test.text}",
                     f"E.true = S.begin = {begin.text}", f"E.false = S.next = {next_label.text}"],
                    start)

    def _evaluated_once(self, expr: ast.Expr) -> Operand:
        """A loop bound or count, evaluated once (a variable is copied to a temporary,
        so changing it inside the loop does not change the number of passes)."""
        value = self.value_of(expr)
        if value.kind in ("local", "global"):
            copy = self.new_temp()
            self.emit("copy", value, result=copy)
            value = copy
        return value

    def for_loop(self, s: ast.ForLoop) -> None:
        """i = a; S.begin: if i <= limit goto E.true (>= for a negative step); goto
        S.next; E.true: S1.code; S1.next: i = i + k; goto S.begin; S.next:"""
        start = len(self.quads)
        first = self.value_of(s.start)
        limit = self._evaluated_once(s.stop)
        var = variable(s.symbol)
        self.emit("alloc", type_operand("int"), result=var, node=s)
        self.emit("copy", first, result=var)
        begin = self.new_label()
        true_label = self.new_label()
        step = self.new_label()
        next_label = self.new_label()
        self.place_label(begin)
        self.emit("if<=" if s.step_value > 0 else "if>=", var, limit, true_label, s)
        self.emit("goto", result=next_label)
        self.place_label(true_label)
        self._loop_body(s.body, next_label, step)
        self.place_label(step)
        # The step stays one instruction, i = i + k, so the loop optimizer can see that
        # i is an induction variable (D51).
        self.emit("+", var, const(s.step_value, "int"), var, s)
        self.emit("goto", result=begin)
        self.place_label(next_label)
        self.record(f"orbit {s.var} from (line {s.line})",
                    [f"S.begin = {begin.text}", f"E.true = {true_label.text}",
                     f"S1.next = {step.text}", f"E.false = S.next = {next_label.text}"], start)

    def times_loop(self, s: ast.TimesLoop) -> None:
        """T = n; C = 0; S.begin: if C < T goto E.true; goto S.next; E.true: S1.code;
        S1.next: C = C + 1; goto S.begin; S.next:"""
        start = len(self.quads)
        count = self._evaluated_once(s.count)
        counter = self.new_temp()
        self.emit("copy", const(0, "int"), result=counter)
        begin = self.new_label()
        true_label = self.new_label()
        step = self.new_label()
        next_label = self.new_label()
        self.place_label(begin)
        self.emit("if<", counter, count, true_label, s)
        self.emit("goto", result=next_label)
        self.place_label(true_label)
        self._loop_body(s.body, next_label, step)
        self.place_label(step)
        self.emit("+", counter, const(1, "int"), counter, s)
        self.emit("goto", result=begin)
        self.place_label(next_label)
        self.record(f"orbit times (line {s.line})",
                    [f"S.begin = {begin.text}", f"E.true = {true_label.text}",
                     f"S1.next = {step.text}", f"E.false = S.next = {next_label.text}"], start)

    def aim(self, s: ast.Aim) -> None:
        """The lecture's switch: T = x; goto Ltest; each case body under its label,
        followed by goto Llast (the default body last); Ltest: one `if T == v goto Lk` per
        value, then goto Ldefault (or Llast); Llast:"""
        start = len(self.quads)
        subject = self.value_of(s.subject)
        if subject.kind != "temp":
            copy = self.new_temp()
            self.emit("copy", subject, result=copy)
            subject = copy
        arm_labels = [self.new_label() for _ in s.arms]
        test = self.new_label()
        last = self.new_label()
        self.emit("goto", result=test)
        default = last
        for arm, arm_label in zip(s.arms, arm_labels):
            if arm.kind == "miss":
                default = arm_label
            self.place_label(arm_label)
            self.statements(arm.body)
            self.emit("goto", result=last)
        self.place_label(test, "test")
        self.quads[-1].source = f"switch test ({expression_text(s.subject)})"
        for arm, arm_label in zip(s.arms, arm_labels):
            for case in arm.labels:
                self.emit("if==", subject, label_constant(case), arm_label, s)
        self.emit("goto", result=default)
        self.place_label(last, "last")
        cases = ", ".join(arm_label.text for arm_label in arm_labels)
        self.record(f"aim (line {s.line})",
                    [f"T = {subject.text}", f"case labels = {cases}", f"Ltest = {test.text}",
                     f"Llast = S.next = {last.text}"], start)


def generate_tac(program: ast.Program) -> TACProgram:
    """Translate a checked program into three-address code."""
    return TACGenerator().generate(program)
