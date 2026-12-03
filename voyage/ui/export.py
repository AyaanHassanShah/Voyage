"""One compilation as a single JSON-ready object (`--json` and the interface's /compile).

PDF phase: all (Phases 2 to 7, plus running the program on the VM).
Concept: the phase pipeline of a compiler (Dragon Book 1.2), as in `voyage/driver.py`.

The phases run in the driver's order with the same functions: scan, parse, check,
generate TAC, optimize (unless switched off), generate target code with peephole, run
on the VM. After each phase the diagnostics are checked; with errors the pipeline stops,
so the object holds the phases that finished plus the diagnostics. As with `--trace`,
the parse trace is kept even when the parse fails, because it ends at the failing step.
Every phase's key is always present (null when the phase did not run).
"""

import io
from dataclasses import dataclass
from typing import TextIO

from voyage import __version__, ops
from voyage.backend.codegen import generate_target, optimize_target
from voyage.backend.vm import StepLimitExceeded, run_vm
from voyage.diagnostics import (
    ERROR_CODES, EXIT_COMPILE_ERROR, EXIT_RUNTIME_ERROR, DiagnosticBag,
)
from voyage.ir.gen import generate_tac
from voyage.lexer.scanner import scan
from voyage.opt.measure import measure
from voyage.opt.pipeline import optimize_program
from voyage.opt.techniques import passes_for
from voyage.parser.grammar import parse_tokens
from voyage.parser.syntax_tree import syntax_tree
from voyage.semantic.checker import check_program
from voyage.ui.export_back import export_asm, export_cfg, export_optimization, export_tac
from voyage.ui.export_front import (
    export_ast, export_dag_sdd, export_dags, export_parse_tree, export_symbols, export_tokens,
    export_trace, export_tree,
)

PHASE_KEYS = ["tokens", "trace", "parse_tree", "ast", "syntax_tree", "symbols", "dags",
              "dag_sdd", "tac", "optimization", "cfg", "asm", "run"]


@dataclass
class ExportOptions:
    filename: str = "prog.voy"   # the name shown in diagnostics
    registers: int = 4           # --regs N
    optimize: bool = True        # False for --no-opt
    run: bool = True             # False: stop after code generation (the Compile button)
    step_limit: int | None = None   # the interface stops runaway programs (D45)
    opt_only: list[str] | None = None   # --opt-only: run only these techniques (D66)


# The interface shows at most this much program output (a runaway `beam` loop could
# otherwise send megabytes to the browser).
MAX_OUTPUT_CHARS = 200_000

# Code of the diagnostic for a run stopped by the step limit. It is not in the error
# table: the limit exists only in the interface, never on the command line.
STEP_LIMIT_CODE = "LIMIT"


def _run_data(output: str, exit_code: int) -> dict:
    truncated = len(output) > MAX_OUTPUT_CHARS
    return {"output": output[:MAX_OUTPUT_CHARS], "exit_code": exit_code,
            "truncated": truncated}


def _step_limit_diagnostic(error: StepLimitExceeded, filename: str) -> dict:
    message = (f"the program was stopped after {error.limit:,} instructions (the "
               "interface's step limit); it probably loops forever: check the loop's "
               "condition")
    line, col = error.instr.line, error.instr.col
    location = filename if line <= 0 else f"{filename}:{line}:{col}"
    return {"code": STEP_LIMIT_CODE, "message": message, "line": line, "col": col,
            "phase": "run-time", "text": f"{location}: error[{STEP_LIMIT_CODE}]: {message}"}


def export_diagnostics(bag: DiagnosticBag, filename: str) -> list[dict]:
    """Every diagnostic in printed order, with its phase and its one-line form."""
    return [{"code": d.code, "message": d.message, "line": d.line, "col": d.col,
             "phase": ERROR_CODES[d.code].phase, "text": d.format(filename)}
            for d in bag.ordered()]


def _empty_result(options: ExportOptions) -> dict:
    result: dict = {"version": __version__, "filename": options.filename,
                    "options": {"registers": options.registers,
                                "optimize": options.optimize},
                    "status": "ok", "phases": []}
    for key in PHASE_KEYS:
        result[key] = None
    result["diagnostics"] = []
    result["exit_code"] = 0
    return result


def _stop(result: dict, bag: DiagnosticBag, options: ExportOptions, status: str,
          exit_code: int) -> dict:
    result["status"] = status
    result["exit_code"] = exit_code
    result["diagnostics"] = export_diagnostics(bag, options.filename)
    return result


def export_compilation(source: str, stdin: TextIO, options: ExportOptions) -> dict:
    """Compile and run `source`; `stdin` is the program's input (read lazily, only by
    `listen`). Returns the whole object described in the module docstring."""
    bag = DiagnosticBag()
    result = _empty_result(options)

    tokens = scan(source, bag)
    if bag.has_errors():
        return _stop(result, bag, options, "compile error", EXIT_COMPILE_ERROR)
    result["tokens"] = export_tokens(tokens)
    result["phases"].append("lexical analysis")

    program = parse_tokens(tokens, bag)
    result["trace"] = export_trace(tokens)
    if program is None or bag.has_errors():
        return _stop(result, bag, options, "compile error", EXIT_COMPILE_ERROR)
    result["parse_tree"] = export_parse_tree(tokens)
    result["ast"] = export_ast(program)
    result["syntax_tree"] = export_tree(syntax_tree(program))
    result["phases"].append("syntax analysis")

    table = check_program(program, bag)
    if bag.has_errors():
        return _stop(result, bag, options, "compile error", EXIT_COMPILE_ERROR)
    result["symbols"] = export_symbols(table)
    result["dags"] = export_dags(program)
    result["dag_sdd"] = export_dag_sdd()
    result["phases"].append("semantic analysis")

    tac = generate_tac(program)
    result["tac"] = export_tac(tac, program)
    result["phases"].append("intermediate code")

    final = tac
    if options.optimize:
        if options.opt_only is None:
            optimized = optimize_program(tac)
        else:
            optimized = optimize_program(tac, passes_for(options.opt_only), once=True)
        executed = None
        if options.run:
            # The interface also measures executed statements (Step 4); the input is read
            # once here and handed on to the VM.
            input_text = stdin.read()
            stdin = io.StringIO(input_text)
            executed = measure(optimized, input_text, options.step_limit)
        result["optimization"] = export_optimization(optimized, executed, options.opt_only)
        final = optimized.optimized
    result["cfg"] = export_cfg(final)
    result["phases"].append("optimization")

    before = generate_target(final, options.registers)
    after = optimize_target(before)
    result["asm"] = export_asm(before, after)
    result["phases"].append("code generation")
    if not options.run:
        return result

    output = io.StringIO()
    try:
        exit_code = run_vm(after.image(), options.registers, stdin, output,
                           options.step_limit)
    except ops.VoyageRuntimeError as error:
        bag.error(error.code, error.message, error.line, error.col)
        result["run"] = _run_data(output.getvalue(), EXIT_RUNTIME_ERROR)
        return _stop(result, bag, options, "run-time error", EXIT_RUNTIME_ERROR)
    except StepLimitExceeded as error:
        result["run"] = _run_data(output.getvalue(), EXIT_RUNTIME_ERROR)
        result["status"] = "step limit"
        result["exit_code"] = EXIT_RUNTIME_ERROR
        result["diagnostics"] = [_step_limit_diagnostic(error, options.filename)]
        return result
    result["run"] = _run_data(output.getvalue(), exit_code)
    result["phases"].append("run")
    result["exit_code"] = exit_code
    return result
