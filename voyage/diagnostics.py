"""Diagnostics: the error reporter shared by every phase of the compiler and the VM.

PDF phase: cross-cutting (used by Phases 2, 3, 4 and 7).
Concept: the error handler of the compiler architecture (Dragon Book 1.2), which every
phase reports into instead of stopping at the first problem.

A phase adds `Diagnostic`s to a `DiagnosticBag` and keeps going so one run shows every
error of that phase. The driver checks `has_errors()` after each phase and stops before
the next one. Diagnostics print as `prog.voy:12:5: error[S303]: undeclared name 'count'`,
sorted by position so the output is the same on every run. The table of codes lives in
`error_codes.py` (split out only because of its length) and is re-exported here.
"""

from dataclasses import dataclass
from enum import Enum

from voyage.error_codes import ERROR_CODES, ErrorCode

__all__ = [
    "Severity", "Diagnostic", "DiagnosticBag", "ERROR_CODES", "ErrorCode",
    "EXIT_OK", "EXIT_USAGE", "EXIT_COMPILE_ERROR", "EXIT_NO_INPUT", "EXIT_RUNTIME_ERROR",
    "exit_code_for_land_value",
]

# Process exit codes. 64, 65, 66 and 70 are the BSD "sysexits" values for usage error,
# bad input data, unreadable input file and internal software error.
EXIT_OK = 0
EXIT_USAGE = 64
EXIT_COMPILE_ERROR = 65
EXIT_NO_INPUT = 66
EXIT_RUNTIME_ERROR = 70


def exit_code_for_land_value(value: int) -> int:
    """Map the `land` value of `launch` to a process exit code.

    Operating systems keep only the low 8 bits of an exit status on POSIX, and Windows
    would show a negative value as a huge unsigned number. Taking the value mod 256
    ourselves gives the same answer on every platform (for example `land -1.` gives 255).
    """
    return value % 256


class Severity(Enum):
    """How serious a diagnostic is. Voyage only reports errors; the enum keeps the
    printed word ("error") in one place."""

    ERROR = "error"


@dataclass(frozen=True)
class Diagnostic:
    """One reported problem. `line` and `col` are 1-based; 0 means "no position"
    (for example a missing `launch` block has no single line to point at)."""

    severity: Severity
    code: str
    message: str
    line: int
    col: int

    def format(self, filename: str) -> str:
        """Return the one-line form, e.g. `prog.voy:12:5: error[S303]: undeclared name 'count'`."""
        location = filename
        if self.line > 0:
            location = f"{location}:{self.line}"
            if self.col > 0:
                location = f"{location}:{self.col}"
        return f"{location}: {self.severity.value}[{self.code}]: {self.message}"

    @property
    def is_runtime(self) -> bool:
        return self.code.startswith("R")


def _sort_key(diagnostic: Diagnostic) -> tuple[int, int]:
    # Positionless diagnostics (line 0) go after all positioned ones.
    no_position = 10 ** 9
    line = diagnostic.line if diagnostic.line > 0 else no_position
    return (line, diagnostic.col)


class DiagnosticBag:
    """Collects the diagnostics of one compilation.

    Phases call `error(...)`; nothing is printed until the driver asks for the sorted
    list, so the order of printing never depends on the order of discovery.
    """

    def __init__(self) -> None:
        self._diagnostics: list[Diagnostic] = []

    def error(self, code: str, message: str, line: int, col: int) -> None:
        """Record an error. An unknown code is a bug in the compiler, not in the
        Voyage program, so it raises instead of being reported."""
        if code not in ERROR_CODES:
            raise ValueError(f"unknown diagnostic code {code!r}; add it to error_codes.py")
        self._diagnostics.append(Diagnostic(Severity.ERROR, code, message, line, col))

    def has_errors(self) -> bool:
        return len(self._diagnostics) > 0

    def __len__(self) -> int:
        return len(self._diagnostics)

    def ordered(self) -> list[Diagnostic]:
        """All diagnostics ordered by position (Python's sort is stable, so two errors
        at the same position keep the order in which they were found)."""
        return sorted(self._diagnostics, key=_sort_key)

    def format_all(self, filename: str) -> list[str]:
        return [diagnostic.format(filename) for diagnostic in self.ordered()]

    def codes(self) -> list[str]:
        """The codes in printed order; convenient for tests."""
        return [diagnostic.code for diagnostic in self.ordered()]
