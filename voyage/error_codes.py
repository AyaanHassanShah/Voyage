"""The table of every diagnostic code the Voyage compiler and VM can report.

PDF phase: cross-cutting (lexical errors for Phase 2, syntax errors for Phase 3,
semantic errors for Phase 4, run-time errors for Phase 7).
Concept: error reporting by phase (Dragon Book 1.2 and 3.1.4, 4.1.3, 6.5).

Every code has a phase, a group, a short title and a small example program that
triggers it. Codes are grouped by range: L1xx lexical, P2xx syntax, S3xx semantic
(tens digit = group from SPEC section 7), R4xx run-time. Codes are never renumbered;
new ones are appended. `docs/report/error_codes.md` lists the same table.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ErrorCode:
    """One entry of the error-code table."""

    code: str
    phase: str           # "lexical", "syntax", "semantic" or "run-time"
    group: str           # SPEC section 7 group, or the phase name again
    title: str           # short description used in docs and tests
    example: str         # a complete Voyage program that triggers the error
    example_input: str = ""  # standard input for run-time examples that need it


def _entry(code: str, phase: str, group: str, title: str, example: str,
           example_input: str = "") -> ErrorCode:
    return ErrorCode(code, phase, group, title, example, example_input)


_LEXICAL = [
    _entry("L101", "lexical", "Lexical", "unknown character",
           "launch\n"
           "  int x = 5 @ 2.\n"
           "halt\n"),
    _entry("L102", "lexical", "Lexical", "unterminated string literal",
           "launch\n"
           "  beam 'hello.\n"
           "halt\n"),
    _entry("L103", "lexical", "Lexical", "unterminated character literal",
           "launch\n"
           "  chr c = `a.\n"
           "halt\n"),
    _entry("L104", "lexical", "Lexical", "empty character literal",
           "launch\n"
           "  chr c = ``.\n"
           "halt\n"),
    _entry("L105", "lexical", "Lexical", "character literal with more than one character",
           "launch\n"
           "  chr c = `ab`.\n"
           "halt\n"),
    _entry("L106", "lexical", "Lexical", "unknown escape sequence",
           "launch\n"
           "  beam 'a\\qb'.\n"
           "halt\n"),
    _entry("L107", "lexical", "Lexical", "malformed number",
           "launch\n"
           "  int x = 12abc.\n"
           "halt\n"),
]

_SYNTAX = [
    _entry("P201", "syntax", "Syntax", "unexpected token",
           "launch\n"
           "  beam 1 + .\n"
           "halt\n"),
    _entry("P202", "syntax", "Syntax", "unexpected end of file",
           "launch\n"
           "  beam 1.\n"),
    _entry("P203", "syntax", "Syntax", "comparison operators cannot be chained",
           "launch\n"
           "  bit b = 1 < 2 < 3.\n"
           "halt\n"),
    _entry("P204", "syntax", "Syntax", "a name, array element or value alone is not a statement",
           "launch\n"
           "  int n.\n"
           "  n.\n"
           "halt\n"),
    _entry("P205", "syntax", "Syntax", "listen needs a variable or array element to read into",
           "launch\n"
           "  listen.\n"
           "halt\n"),
    _entry("P206", "syntax", "Syntax", "beam is followed by something that is not a value",
           "launch\n"
           "  beam , 1.\n"
           "halt\n"),
    _entry("P207", "syntax", "Syntax", "a declaration needs a name",
           "launch\n"
           "  int.\n"
           "halt\n"),
    _entry("P208", "syntax", "Syntax", "missing '.' at the end of a statement",
           "launch\n"
           "  int x = 5\n"
           "  beam x.\n"
           "halt\n"),
]

_NAMES = [
    _entry("S301", "semantic", "Names", "name redeclared in the same scope",
           "launch\n"
           "  int x.\n"
           "  int x.\n"
           "halt\n"),
    _entry("S302", "semantic", "Names", "declaring the built-in name 'size'",
           "launch\n"
           "  int size = 3.\n"
           "halt\n"),
    _entry("S303", "semantic", "Names", "undeclared name",
           "launch\n"
           "  beam count.\n"
           "halt\n"),
    _entry("S304", "semantic", "Names", "name used before its declaration",
           "launch\n"
           "  beam x.\n"
           "  int x = 1.\n"
           "halt\n"),
    _entry("S305", "semantic", "Names", "mission used as a variable, or variable called",
           "mission greet()\n"
           "end\n"
           "launch\n"
           "  int x = greet.\n"
           "halt\n"),
]

_TYPES = [
    _entry("S310", "semantic", "Types", "type mismatch in assignment",
           "launch\n"
           "  int x.\n"
           "  x = 'seven'.\n"
           "halt\n"),
    _entry("S311", "semantic", "Types", "type mismatch in initializer",
           "launch\n"
           "  int x = 2.5.\n"
           "halt\n"),
    _entry("S312", "semantic", "Types", "operand types do not fit the operator",
           "launch\n"
           "  beam 1 + 'a'.\n"
           "halt\n"),
    _entry("S313", "semantic", "Types", "condition is not of type bit",
           "launch\n"
           "  if 1 then beam 1. end\n"
           "halt\n"),
    _entry("S314", "semantic", "Types", "'%' needs int operands",
           "launch\n"
           "  beam 5.0 % 2.0.\n"
           "halt\n"),
    _entry("S315", "semantic", "Types", "whole-array assignment",
           "launch\n"
           "  int a[2].\n"
           "  int b[2].\n"
           "  a = b.\n"
           "halt\n"),
    _entry("S316", "semantic", "Types", "indexing a name that is not an array",
           "launch\n"
           "  int x.\n"
           "  beam x[0].\n"
           "halt\n"),
    _entry("S317", "semantic", "Types", "array used without an index where a scalar is needed",
           "launch\n"
           "  int a[3].\n"
           "  beam a + 1.\n"
           "halt\n"),
]

_CASTS = [
    _entry("S320", "semantic", "Casts", "cast from a type the cast table does not allow",
           "launch\n"
           "  beam real('a').\n"
           "halt\n"),
]

_MISSIONS = [
    _entry("S330", "semantic", "Missions", "wrong number of arguments",
           "mission int square(int n)\n"
           "  land n * n.\n"
           "end\n"
           "launch\n"
           "  beam square(1, 2).\n"
           "halt\n"),
    _entry("S331", "semantic", "Missions", "argument types match no mission",
           "mission int square(int n)\n"
           "  land n * n.\n"
           "end\n"
           "launch\n"
           "  beam square('a').\n"
           "halt\n"),
    _entry("S332", "semantic", "Missions", "ambiguous overloaded call",
           "mission f(int a, real b)\n"
           "end\n"
           "mission f(real a, int b)\n"
           "end\n"
           "launch\n"
           "  f(1, 1).\n"
           "halt\n"),
    _entry("S333", "semantic", "Missions", "overloads differ only in result type",
           "mission int f(int a)\n"
           "  land a.\n"
           "end\n"
           "mission real f(int a)\n"
           "  land 1.0.\n"
           "end\n"
           "launch\n"
           "halt\n"),
    _entry("S334", "semantic", "Missions", "'land' value has the wrong type",
           "mission int f()\n"
           "  land 'a'.\n"
           "end\n"
           "launch\n"
           "halt\n"),
    _entry("S335", "semantic", "Missions", "'land' with a value in a mission without a result",
           "mission g()\n"
           "  land 1.\n"
           "end\n"
           "launch\n"
           "halt\n"),
    _entry("S336", "semantic", "Missions", "bare 'land.' in a mission with a result",
           "mission int f()\n"
           "  land.\n"
           "end\n"
           "launch\n"
           "halt\n"),
    _entry("S337", "semantic", "Missions", "result mission can reach 'end' without 'land'",
           "mission int f(int n)\n"
           "  if n > 0 then\n"
           "    land 1.\n"
           "  end\n"
           "end\n"
           "launch\n"
           "halt\n"),
    _entry("S338", "semantic", "Missions", "mission without a result used as a value",
           "mission greet()\n"
           "end\n"
           "launch\n"
           "  int x = greet().\n"
           "halt\n"),
]

_PROGRAM = [
    _entry("S340", "semantic", "Program", "missing 'launch' block",
           "int x = 1.\n"),
    _entry("S341", "semantic", "Program", "more than one 'launch' block",
           "launch\n"
           "halt\n"
           "launch\n"
           "halt\n"),
    _entry("S342", "semantic", "Program", "exit code is not an int",
           "launch\n"
           "  land 'oops'.\n"
           "halt\n"),
    _entry("S343", "semantic", "Program", "global initializer is not a constant expression",
           "int a = 1.\n"
           "int b = a + 1.\n"
           "launch\n"
           "halt\n"),
    _entry("S344", "semantic", "Program", "declaration or mission after the 'launch' block",
           "launch\n"
           "halt\n"
           "int x.\n"),
]

_LOOPS = [
    _entry("S350", "semantic", "Loops", "loop step is 0",
           "launch\n"
           "  orbit i from 1 to 3 by 0\n"
           "  end\n"
           "halt\n"),
    _entry("S351", "semantic", "Loops", "loop step is not an integer literal",
           "launch\n"
           "  int k = 2.\n"
           "  orbit i from 1 to 9 by k\n"
           "  end\n"
           "halt\n"),
    _entry("S352", "semantic", "Loops", "assignment to the loop variable",
           "launch\n"
           "  orbit i from 1 to 3\n"
           "    i = 5.\n"
           "  end\n"
           "halt\n"),
    _entry("S353", "semantic", "Loops", "'times' count is not an int",
           "launch\n"
           "  orbit 2.5 times\n"
           "  end\n"
           "halt\n"),
    _entry("S354", "semantic", "Loops", "'eject' outside a loop",
           "launch\n"
           "  eject.\n"
           "halt\n"),
    _entry("S355", "semantic", "Loops", "'skip' outside a loop",
           "launch\n"
           "  skip.\n"
           "halt\n"),
    _entry("S356", "semantic", "Loops", "loop bound is not an int",
           "launch\n"
           "  orbit i from 1.5 to 3\n"
           "  end\n"
           "halt\n"),
]

_SWITCH = [
    _entry("S360", "semantic", "Switch", "'aim' subject is not int or chr",
           "launch\n"
           "  aim 'a'\n"
           "    hit 1 beam 1.\n"
           "  end\n"
           "halt\n"),
    _entry("S361", "semantic", "Switch", "'hit' label has the wrong type",
           "launch\n"
           "  int x = 1.\n"
           "  aim x\n"
           "    hit `a` beam 1.\n"
           "  end\n"
           "halt\n"),
    _entry("S362", "semantic", "Switch", "'hit' label is not a literal",
           "launch\n"
           "  int x = 1.\n"
           "  int y = 1.\n"
           "  aim x\n"
           "    hit y beam 1.\n"
           "  end\n"
           "halt\n"),
    _entry("S363", "semantic", "Switch", "duplicate 'hit' label",
           "launch\n"
           "  int x = 1.\n"
           "  aim x\n"
           "    hit 1 beam 1.\n"
           "    hit 1 beam 2.\n"
           "  end\n"
           "halt\n"),
    _entry("S364", "semantic", "Switch", "'miss' is not last or appears twice",
           "launch\n"
           "  int x = 1.\n"
           "  aim x\n"
           "    miss beam 0.\n"
           "    hit 1 beam 1.\n"
           "  end\n"
           "halt\n"),
    _entry("S365", "semantic", "Switch", "'aim' has no 'hit'",
           "launch\n"
           "  int x = 1.\n"
           "  aim x\n"
           "    miss beam 0.\n"
           "  end\n"
           "halt\n"),
]

_ARRAYS = [
    _entry("S370", "semantic", "Arrays", "array size is not a positive int literal",
           "launch\n"
           "  int a[0].\n"
           "halt\n"),
    _entry("S371", "semantic", "Arrays", "initializer has more values than the array size",
           "launch\n"
           "  int a[2] = [1, 2, 3].\n"
           "halt\n"),
    _entry("S372", "semantic", "Arrays", "array without size needs an initializer",
           "launch\n"
           "  int a[].\n"
           "halt\n"),
    _entry("S373", "semantic", "Arrays", "array index is not an int",
           "launch\n"
           "  int a[3].\n"
           "  beam a[1.5].\n"
           "halt\n"),
]

_SWAP = [
    _entry("S380", "semantic", "Swap", "'swap' operands have different types",
           "launch\n"
           "  int x.\n"
           "  real y.\n"
           "  swap x, y.\n"
           "halt\n"),
    _entry("S381", "semantic", "Swap", "'swap' operand is not a variable or array element",
           "launch\n"
           "  int x.\n"
           "  swap x, 1.\n"
           "halt\n"),
]

_RUNTIME = [
    _entry("R401", "run-time", "Run-time", "array index out of range",
           "launch\n"
           "  int a[3].\n"
           "  int i = 5.\n"
           "  beam a[i].\n"
           "halt\n"),
    _entry("R402", "run-time", "Run-time", "division by zero",
           "launch\n"
           "  int z.\n"
           "  listen z.\n"
           "  beam 10 / z.\n"
           "halt\n",
           "0\n"),
    _entry("R403", "run-time", "Run-time", "'%' by zero",
           "launch\n"
           "  int z.\n"
           "  listen z.\n"
           "  beam 10 % z.\n"
           "halt\n",
           "0\n"),
    _entry("R404", "run-time", "Run-time", "bad or missing 'listen' input",
           "launch\n"
           "  int x.\n"
           "  listen x.\n"
           "halt\n",
           "abc\n"),
    _entry("R405", "run-time", "Run-time", "chr() code out of range",
           "launch\n"
           "  int n.\n"
           "  listen n.\n"
           "  beam chr(n).\n"
           "halt\n",
           "-1\n"),
    _entry("R406", "run-time", "Run-time", "call depth limit exceeded (runaway recursion)",
           "mission int down(int n)\n"
           "  land down(n + 1).\n"
           "end\n"
           "launch\n"
           "  beam down(0).\n"
           "halt\n"),
]


def _build_table() -> dict[str, ErrorCode]:
    table: dict[str, ErrorCode] = {}
    groups = [_LEXICAL, _SYNTAX, _NAMES, _TYPES, _CASTS, _MISSIONS, _PROGRAM,
              _LOOPS, _SWITCH, _ARRAYS, _SWAP, _RUNTIME]
    for group in groups:
        for entry in group:
            if entry.code in table:
                raise ValueError(f"duplicate error code {entry.code}")
            table[entry.code] = entry
    return table


# Every known code, in table order (lexical first, run-time last).
ERROR_CODES: dict[str, ErrorCode] = _build_table()
