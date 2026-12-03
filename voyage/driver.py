"""Compiler driver: runs the phases in order and stops at the first phase with errors.

PDF phase: Phase 1 (compiler architecture) - this module *is* the architecture diagram.
Concept: the phases of a compiler and the passes that connect them (Dragon Book 1.2).

The pipeline is: scanner -> parser -> semantic checker -> TAC generator -> optimizer ->
code generator -> VM. Each phase reads the artifact of the previous one from the
`Session` and writes its own. After every phase the driver looks at the shared
`DiagnosticBag`; if the phase reported anything it prints all of it and stops, because
later phases assume earlier ones succeeded. The whole front end (through semantic
analysis) always runs (D30); later phases run as far as the requested sections need.
"""

import io
from dataclasses import dataclass, field
from typing import Callable, TextIO

from voyage import BUILT_STAGE, ops
from voyage.backend.codegen import format_asm, generate_target, optimize_target
from voyage.backend.vm import run_vm
from voyage.diagnostics import EXIT_COMPILE_ERROR, EXIT_OK, EXIT_RUNTIME_ERROR, DiagnosticBag
from voyage.ir.gen import generate_tac
from voyage.ir.lecture_tac import (
    format_lecture_listing, format_program_indirect, format_program_quadruples,
    format_program_triples,
)
from voyage.ir.sdt import format_program_sdt
from voyage.ir.tac import format_listing
from voyage.ir.tac_interp import run_tac
from voyage.lexer.scanner import format_token_table, scan
from voyage.opt.cfg import cfg_dot, format_cfg
from voyage.opt.passes.loops import describe_loops
from voyage.opt.measure import Executed, measure
from voyage.opt.opt_report import format_lecture_optimization
from voyage.opt.techniques import passes_for
from voyage.opt.pipeline import format_optimization, optimize_program
from voyage.parser.ast_printer import format_ast
from voyage.parser.syntax_tree import format_syntax_tree, syntax_tree
from voyage.parser.grammar import BUILD_DIR, parse_tokens
from voyage.parser.trace import format_trace
from voyage.semantic.checker import check_program
from voyage.semantic.dag import format_program_dags, program_expressions
from voyage.semantic.sdd import format_program_sdd
from voyage.semantic.symbol_view import format_operations, format_symbol_tables
from voyage.semantic.type_sdt import format_type_checking


@dataclass(frozen=True)
class Section:
    """An output section of the CLI, e.g. `--tokens`, printed under `=== TOKENS ===`."""

    name: str    # the CLI flag without the leading dashes
    stage: int   # the build stage that provides it
    title: str   # the word in the header line


# Pipeline order: when several flags are given, sections print in this order.
SECTIONS: list[Section] = [
    Section("tokens", 1, "TOKENS"),
    Section("trace", 2, "TRACE"),
    Section("ast", 2, "AST"),
    Section("ast-detail", 2, "AST (DETAIL)"),
    Section("symbols", 4, "SYMBOLS"),
    Section("symbols-detail", 4, "SYMBOLS (DETAIL)"),
    Section("dag", 4, "DAG"),
    Section("sdd", 4, "SDD"),
    Section("tac", 5, "TAC"),
    Section("tac-detail", 5, "TAC (DETAIL)"),
    Section("quads", 5, "QUADRUPLES"),
    Section("triples", 5, "TRIPLES"),
    Section("indirect", 5, "INDIRECT TRIPLES"),
    Section("sdt", 5, "SDT"),
    Section("opt", 6, "OPT"),
    Section("opt-detail", 6, "OPT (DETAIL)"),
    Section("cfg", 6, "CFG"),
    Section("asm", 7, "ASM"),
    Section("run", 7, "RUN"),
]

SECTION_BY_NAME: dict[str, Section] = {section.name: section for section in SECTIONS}

# Tool modes work without a source program. Value = the build stage that provides it.
# `--report` exists from Stage 3 and regenerates the artifacts of every stage built so
# far; later stages add their own material to it.
TOOL_STAGES: dict[str, int] = {
    "dfa": 1,
    "bnf": 2,
    "tables": 3,
    "report": 3,
    "automaton": 9,
    "ui": 9,
}

# The test-only TAC interpreter executes programs from Stage 5 on, before the VM exists.
EXECUTOR_STAGES: dict[str, int] = {"tac": 5, "vm": 7}


@dataclass
class Request:
    """What to compile and what to show."""

    filename: str            # name used in diagnostics, e.g. "prog.voy"
    source: str              # the program text
    sections: list[str]      # section names, any order (printing follows SECTIONS)
    optimize: bool = True    # False for --no-opt
    registers: int = 4       # --regs N
    executor: str = "vm"     # "vm" (target code) or "tac" (TAC interpreter, for tests)
    through_stage: int = 0   # run phases at least up to this stage, even with no sections
    symbol_log: bool = False   # --symbols --log: also print the operations log
    opt_only: list[str] | None = None   # --opt-only: the technique names to run


@dataclass
class Session:
    """Everything one compilation produces. Each phase fills in its own artifact."""

    request: Request
    stdin: TextIO
    stdout: TextIO
    stderr: TextIO
    diagnostics: DiagnosticBag = field(default_factory=DiagnosticBag)
    sections_printed: int = 0
    # Artifacts, filled in phase by phase (typed precisely as the stages are built).
    tokens: object = None
    ast: object = None
    symbols: object = None
    tac: object = None
    optimized_tac: object = None
    target_code: object = None


@dataclass(frozen=True)
class Phase:
    name: str
    stage: int
    run: Callable[[Session], None]


def _lexical_phase(session: Session) -> None:
    """Phase 2: source text -> tokens. The token table is printed even when there are
    lexical errors, so the student can see which tokens were still recognized."""
    tokens = scan(session.request.source, session.diagnostics)
    session.tokens = tokens
    print_section(session, "tokens", format_token_table(tokens))


def _syntax_phase(session: Session) -> None:
    """Phase 3: tokens -> AST. The trace is printed even after a syntax error (it ends
    at the failing step); the AST only when the parse succeeded."""
    program = parse_tokens(session.tokens, session.diagnostics)
    session.ast = program
    if "trace" in session.request.sections:
        print_section(session, "trace", format_trace(session.tokens))
    if program is not None and not session.diagnostics.has_errors():
        print_section(session, "ast", format_syntax_tree(syntax_tree(program)))
        print_section(session, "ast-detail", format_ast(program))


def _semantic_phase(session: Session) -> None:
    """Phase 4: check the AST and annotate it. The sections print only for a program
    without semantic errors (an erroneous program's annotations are incomplete)."""
    session.symbols = check_program(session.ast, session.diagnostics)
    if session.diagnostics.has_errors():
        return
    symbol_lines = format_symbol_tables(session.symbols)
    if session.request.symbol_log:
        symbol_lines += ["", "Symbol-table operations"] + format_operations(session.symbols)
    print_section(session, "symbols", symbol_lines)
    print_section(session, "symbols-detail", session.symbols.format())
    if "dag" in session.request.sections:
        print_section(session, "dag", format_program_dags(session.ast))
    if "sdd" in session.request.sections:
        sdd_lines = format_program_sdd(session.ast)
        sdd_lines += [""] + format_type_checking(program_expressions(session.ast))
        print_section(session, "sdd", sdd_lines)


def _intermediate_phase(session: Session) -> None:
    """Phase 5: annotated AST -> three-address code."""
    session.tac = generate_tac(session.ast)
    print_section(session, "tac", format_lecture_listing(session.tac))
    print_section(session, "tac-detail", format_listing(session.tac))
    print_section(session, "quads", format_program_quadruples(session.tac))
    print_section(session, "triples", format_program_triples(session.tac))
    print_section(session, "indirect", format_program_indirect(session.tac))
    if "sdt" in session.request.sections:
        print_section(session, "sdt", format_program_sdt(session.ast))


def _measured(session: Session, result) -> Executed | None:
    """The executed counts of `--opt`, only when the program is also run. The input is
    read here once and handed on to the run, so the program reads it as usual."""
    if "run" not in session.request.sections:
        return None
    input_text = session.stdin.read()
    session.stdin = io.StringIO(input_text)
    return measure(result, input_text)


def _optimization_phase(session: Session) -> None:
    """Phase 6: TAC -> optimized TAC (skipped with --no-opt). `--cfg` shows the flow
    graphs of the code that will run: optimized, or the original with --no-opt."""
    final = session.tac
    if session.request.optimize:
        only = None
        if session.request.opt_only:
            only = passes_for(session.request.opt_only)   # --opt-only: one round, these passes
        result = optimize_program(session.tac, only, once=only is not None)
        session.optimized_tac = result.optimized
        final = result.optimized
        if "opt" in session.request.sections:
            executed = _measured(session, result)
            print_section(session, "opt", format_lecture_optimization(result, executed))
        if "opt-detail" in session.request.sections:
            print_section(session, "opt-detail", format_optimization(result))
    if "cfg" in session.request.sections:
        lines: list[str] = []
        for func in final.functions:
            lines += format_cfg(func) + describe_loops(func.quads) + [""]
        BUILD_DIR.mkdir(parents=True, exist_ok=True)
        dot_path = BUILD_DIR / "cfg.dot"
        dot_path.write_text(cfg_dot(final.functions), encoding="utf-8", newline="\n")
        lines.append("(graph written to build/cfg.dot)")
        print_section(session, "cfg", lines)


def _codegen_phase(session: Session) -> None:
    """Phase 7: TAC (optimized unless --no-opt) -> target code, then peephole."""
    tac = session.optimized_tac if session.optimized_tac is not None else session.tac
    before = generate_target(tac, session.request.registers)
    session.target_code = optimize_target(before)
    if "asm" in session.request.sections:
        print_section(session, "asm", format_asm(before, session.target_code))


def _execute(session: Session) -> int:
    """Run the compiled program and return its exit code (70 after a run-time error):
    on the VM normally, or with the TAC interpreter (executor "tac", used by tests)."""
    start_section(session, "run")
    program = session.optimized_tac if session.optimized_tac is not None else session.tac
    try:
        if session.request.executor == "vm":
            return run_vm(session.target_code.image(), session.request.registers,
                          session.stdin, session.stdout)
        return run_tac(program, session.stdin, session.stdout)
    except ops.VoyageRuntimeError as error:
        session.diagnostics.error(error.code, error.message, error.line, error.col)
        report_diagnostics(session)
        return EXIT_RUNTIME_ERROR


PHASES: list[Phase] = [
    Phase("lexical analysis", 1, _lexical_phase),
    Phase("syntax analysis", 2, _syntax_phase),
    Phase("semantic analysis", 4, _semantic_phase),
    Phase("intermediate code", 5, _intermediate_phase),
    Phase("optimization", 6, _optimization_phase),
    Phase("code generation", 7, _codegen_phase),
]


def section_stage(name: str, executor: str) -> int:
    """The stage a section needs. `run` depends on which executor runs the program."""
    if name == "run":
        return EXECUTOR_STAGES[executor]
    return SECTION_BY_NAME[name].stage


# Every compilation runs the whole front end (scanner, parser, semantic checker), so a
# program with errors is always rejected with exit code 65, whichever sections were asked
# for: `--tokens` on a program with a type error still reports the type error.
FRONT_END_STAGE = 4


def stage_needed(request: Request) -> int:
    """The last pipeline stage that must run: at least the whole front end (as far as it
    is built), and as far as every requested section needs."""
    needed = max(request.through_stage, min(FRONT_END_STAGE, BUILT_STAGE))
    for name in request.sections:
        needed = max(needed, section_stage(name, request.executor))
    return needed


def print_section(session: Session, name: str, lines: list[str]) -> None:
    """Print one output section under its `=== TITLE ===` header, if it was requested.

    The program's own output (section `run`) gets no header when it is the only
    section, so `voy prog.voy` prints exactly what the program beams.
    """
    if name not in session.request.sections:
        return
    start_section(session, name)
    # Blank lines at the start or end of a section are dropped, so exactly one blank
    # line (written by start_section) separates every two sections.
    first, last = 0, len(lines)
    while first < last and lines[first] == "":
        first += 1
    while last > first and lines[last - 1] == "":
        last -= 1
    for line in lines[first:last]:
        session.stdout.write(line + "\n")


def start_section(session: Session, name: str) -> None:
    """Write a section's header: a blank line between sections, then `=== TITLE ===`.
    The program's own output (section `run`) has no header when it is the only section."""
    out = session.stdout
    only_run = session.request.sections == ["run"]
    if not (name == "run" and only_run):
        if session.sections_printed > 0:
            out.write("\n")
        out.write(f"=== {SECTION_BY_NAME[name].title} ===\n")
    session.sections_printed += 1


def report_diagnostics(session: Session) -> None:
    for line in session.diagnostics.format_all(session.request.filename):
        session.stderr.write(line + "\n")


def compile_and_run(request: Request, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    """Run every phase the request needs and return the process exit code."""
    last_stage = stage_needed(request)
    if last_stage > BUILT_STAGE:
        raise ValueError(f"request needs Stage {last_stage}, but only Stage {BUILT_STAGE} is built")
    session = Session(request, stdin, stdout, stderr)
    for phase in PHASES:
        if phase.stage > last_stage:
            break
        phase.run(session)
        if session.diagnostics.has_errors():
            # Later phases assume a correct input, so stop here (SPEC: every phase
            # reports all its errors, then the driver stops).
            report_diagnostics(session)
            return EXIT_COMPILE_ERROR
    if "run" in request.sections:
        return _execute(session)
    return EXIT_OK
