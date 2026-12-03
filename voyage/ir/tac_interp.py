"""An interpreter for three-address code: the oracle that the optimizer is tested against.

PDF phase: Phase 5 (validating the intermediate code), used again in Phase 6.
Concept: executing intermediate code directly; activation records on a control stack
(Dragon Book 7.2, "stack allocation of space").

Each call pushes a `Frame` (an activation record) holding the function's variables and
temporaries, its program counter and the place the caller wants the result. The main loop
fetches the quadruple at the program counter of the top frame and executes it with the
run-time semantics of `voyage/ops.py`. Arrays are objects passed by reference; scalars
are copied. Run-time errors (R401-R406) carry the source line and column of the
instruction that failed.
"""

import re
from dataclasses import dataclass, field
from typing import TextIO

from voyage import ops
from voyage.diagnostics import exit_code_for_land_value
from voyage.ir.tac import ARITHMETIC, CASTS, RELATIONAL, WIDTHS, Operand, Quad, TACFunction, TACProgram

CALL_DEPTH_LIMIT = 10_000
_INT_WORD = re.compile(r"^[+-]?[0-9]+$")
_REAL_WORD = re.compile(r"^[+-]?[0-9]+(\.[0-9]+)?$")


@dataclass
class ArrayValue:
    """A Voyage array at run time: the elements and the byte width of one element."""

    name: str
    elements: list
    width: int


def _article(type_name: str) -> str:
    """'an int', 'a real', ... for messages."""
    return f"an {type_name}" if type_name == "int" else f"a {type_name}"


def source_name(ir_name: str) -> str:
    """`nums.2` -> `nums`: the name the programmer wrote, for error messages."""
    return ir_name.split(".")[0]


class InputReader:
    """`listen` input (SPEC section 6 and the build prompt 4.3): int, real and bit read
    the next word, chr the next non-blank character, str the rest of the current line,
    or the next line if nothing is left on the current one.

    The input is read lazily, one line at a time, only when a `listen` needs more
    characters: a program without `listen` never touches standard input, and a user can
    type the input interactively. `buffer` holds the current line, `position` the next
    unread character in it."""

    def __init__(self, stream: TextIO) -> None:
        self.stream = stream
        self.buffer = ""
        self.position = 0

    def _current(self) -> str:
        """The next unread character, reading another line if the current one is used
        up; "" at the end of the input."""
        while self.position >= len(self.buffer):
            line = self.stream.readline()
            if line == "":
                return ""
            self.buffer = line
            self.position = 0
        return self.buffer[self.position]

    def _skip(self, characters: str) -> None:
        while self._current() != "" and self._current() in characters:
            self.position += 1

    def read(self, type_name: str) -> ops.Value:
        if type_name == "str":
            return self._line()
        self._skip(" \t\r\n")
        if self._current() == "":
            raise ops.VoyageRuntimeError("R404", "no more input for 'listen' "
                                                 f"(expected {_article(type_name)})")
        if type_name == "chr":
            char = self._current()
            self.position += 1
            return char
        # A word never crosses a line end, so it lies inside the current buffer.
        start = self.position
        while self.position < len(self.buffer) and self.buffer[self.position] not in " \t\r\n":
            self.position += 1
        word = self.buffer[start:self.position]
        if type_name == "int" and _INT_WORD.match(word):
            return int(word)
        if type_name == "real" and _REAL_WORD.match(word):
            return float(word)
        if type_name == "bit" and word in ("on", "off"):
            return word == "on"
        raise ops.VoyageRuntimeError("R404", "bad input for 'listen': expected "
                                             f"{_article(type_name)} "
                                             f"but found '{word}'")

    def _line(self) -> str:
        self._skip(" \t")
        if self._current() == "\n":
            self.position += 1   # the current line is used up: take the next one
        if self._current() == "":
            raise ops.VoyageRuntimeError("R404", "no more input for 'listen' (expected a str)")
        end = self.buffer.find("\n", self.position)
        if end < 0:
            end = len(self.buffer)   # the last line of the input has no newline
        line = self.buffer[self.position:end].rstrip("\r")
        self.position = end + 1
        return line


class Output:
    """`beam` output: items separated by one space, a newline at the end."""

    def __init__(self, stream: TextIO) -> None:
        self.stream = stream
        self.line_started = False

    def item(self, value: ops.Value) -> None:
        if self.line_started:
            self.stream.write(" ")
        self.stream.write(ops.format_value(value))
        self.line_started = True

    def newline(self) -> None:
        self.stream.write("\n")
        self.line_started = False


@dataclass
class Frame:
    function: TACFunction
    labels: dict[str, int]
    values: dict[Operand, object] = field(default_factory=dict)
    pc: int = 0
    params: list = field(default_factory=list)   # values pushed by `param`, not yet used
    return_to: Operand | None = None              # where the caller wants the result


class TacStepLimit(Exception):
    """A counted run (`count_executed` in `voyage/opt/measure.py`) went over its limit."""


class TACInterpreter:
    def __init__(self, program: TACProgram, stdin: TextIO, stdout: TextIO) -> None:
        self.program = program
        self.functions = {f.name: f for f in program.functions}
        self.globals: dict[Operand, object] = {}
        self.input = InputReader(stdin)
        self.output = Output(stdout)
        self._labels: dict[str, dict[str, int]] = {}
        # Statements executed (labels and begin/end markers not counted), for the
        # "TAC statements executed" row of `--opt`; an optional limit stops a runaway
        # measurement in the interface.
        self.executed = 0
        self.step_limit: int | None = None

    def _count(self, quad: Quad) -> None:
        if quad.op in ("label", "begin", "end"):
            return
        self.executed += 1
        if self.step_limit is not None and self.executed > self.step_limit:
            raise TacStepLimit(f"stopped after {self.step_limit} statements")

    def run(self) -> int:
        """Run the global initialization, then `launch`. Returns the exit code; raises
        ops.VoyageRuntimeError (with .line and .col) on a run-time error."""
        self._execute(TACFunction("<globals>", [], self.program.globals), [])
        result = self._execute(self.functions["launch"], [])
        return exit_code_for_land_value(result if isinstance(result, int) else 0)

    def _frame(self, func: TACFunction, args: list) -> Frame:
        if func.name not in self._labels:
            self._labels[func.name] = {quad.result.text: index
                                       for index, quad in enumerate(func.quads)
                                       if quad.op == "label"}
        frame = Frame(func, self._labels[func.name])
        for param, value in zip(func.params, args):
            frame.values[param] = value
        return frame

    def _execute(self, func: TACFunction, args: list) -> object:
        stack = [self._frame(func, args)]
        while True:
            frame = stack[-1]
            if frame.pc >= len(frame.function.quads):
                value = None                       # fell off the end: plain return
            else:
                quad = frame.function.quads[frame.pc]
                frame.pc += 1
                self._count(quad)
                try:
                    if quad.op == "call":
                        stack.append(self._call(frame, quad, len(stack)))
                        continue
                    if quad.op != "return":
                        self._step(frame, quad)
                        continue
                    value = None if quad.arg1 is None else self._get(frame, quad.arg1)
                except ops.VoyageRuntimeError as error:
                    error.line, error.col = quad.line, quad.col
                    raise
            stack.pop()
            if not stack:
                return value
            if frame.return_to is not None:
                self._set(stack[-1], frame.return_to, value)

    def _call(self, frame: Frame, quad: Quad, depth: int) -> Frame:
        if depth >= CALL_DEPTH_LIMIT:
            raise ops.VoyageRuntimeError("R406", f"call depth limit of {CALL_DEPTH_LIMIT} "
                                                 "exceeded (runaway recursion?)")
        count = quad.arg2.value
        args = frame.params[len(frame.params) - count:]
        del frame.params[len(frame.params) - count:]
        callee = self._frame(self.functions[quad.arg1.text], args)
        callee.return_to = quad.result
        return callee

    def _get(self, frame: Frame, operand: Operand) -> object:
        if operand.kind == "const":
            return operand.value
        if operand.kind == "global":
            return self.globals[operand]
        return frame.values[operand]

    def _set(self, frame: Frame, operand: Operand, value: object) -> None:
        if operand.kind == "global":
            self.globals[operand] = value
        else:
            frame.values[operand] = value

    def _step(self, frame: Frame, quad: Quad) -> None:
        op, a, b, r = quad.op, quad.arg1, quad.arg2, quad.result
        if op == "copy":
            self._set(frame, r, self._get(frame, a))
        elif op in ARITHMETIC or op in RELATIONAL:
            self._set(frame, r, ops.binary(op, self._get(frame, a), self._get(frame, b)))
        elif op == "neg":
            self._set(frame, r, ops.unary("-", self._get(frame, a)))
        elif op == "not":
            self._set(frame, r, ops.unary("not", self._get(frame, a)))
        elif op in CASTS:
            self._set(frame, r, ops.cast(op, self._get(frame, a)))
        elif op == "goto":
            frame.pc = frame.labels[r.text]
        elif op.startswith("if") and op[2:] in RELATIONAL:
            if ops.binary(op[2:], self._get(frame, a), self._get(frame, b)):
                frame.pc = frame.labels[r.text]
        elif op == "iftrue" or op == "iffalse":
            if bool(self._get(frame, a)) == (op == "iftrue"):
                frame.pc = frame.labels[r.text]
        elif op == "param":
            frame.params.append(self._get(frame, a))
        elif op == "load":
            array = self._get(frame, a)
            self._set(frame, r, array.elements[self._get(frame, b) // array.width])
        elif op == "store":
            array = self._get(frame, r)
            array.elements[self._get(frame, a) // array.width] = self._get(frame, b)
        elif op == "boundscheck":
            array, index = self._get(frame, a), self._get(frame, b)
            if not 0 <= index < len(array.elements):
                raise ops.VoyageRuntimeError("R401", f"index {index} is out of range for array "
                                                     f"'{array.name}' of size {len(array.elements)}")
        elif op == "size":
            self._set(frame, r, len(self._get(frame, a).elements))
        elif op == "read":
            self._set(frame, r, self.input.read(a.value[0]))
        elif op == "print":
            self.output.item(self._get(frame, a))
        elif op == "println":
            self.output.newline()
        elif op == "alloc":
            self._allocate(frame, a, r)
        elif op not in ("label", "begin", "end"):
            raise ValueError(f"the TAC interpreter does not know {op!r}")

    def _allocate(self, frame: Frame, kind: Operand, target: Operand) -> None:
        type_name, size = kind.value
        default = ops.DEFAULT_VALUES[type_name]
        if size is None:
            self._set(frame, target, default)
        else:
            self._set(frame, target, ArrayValue(source_name(target.text), [default] * size,
                                                WIDTHS[type_name]))


def run_tac(program: TACProgram, stdin: TextIO, stdout: TextIO) -> int:
    return TACInterpreter(program, stdin, stdout).run()
