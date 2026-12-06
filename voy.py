"""Command-line entry point of the Voyage compiler:  python voy.py PROG.voy [flags]

PDF phase: Phase 1 (compiler architecture: the user-facing front of the pipeline).
Concept: compiler driver / command-line interface.

The CLI has two modes. Program mode compiles a .voy file and prints the requested
sections (tokens, trace, AST, ..., run) in pipeline order; with no section flag it runs
the program; --json prints every phase as one JSON object instead. Tool mode (--tables,
--automaton, --bnf, --dfa, --report) works without a program and writes report material;
--ui starts the browser interface.
Flags whose build stage is not finished yet print "not implemented until Stage N" and
exit with the usage code 64.
"""

import argparse
import io
import json
import os
import sys
from pathlib import Path
from typing import Mapping, NoReturn

from voyage import BUILT_STAGE
from voyage.diagnostics import EXIT_NO_INPUT, EXIT_USAGE
from voyage.driver import SECTIONS, TOOL_STAGES, Request, compile_and_run, section_stage
from voyage.grammar_tool.automaton import AUTOMATON_METHODS
from voyage.grammar_tool.automaton_files import write_grammar_automata
from voyage.grammar_tool.grammars import GRAMMAR_NAMES
from voyage.grammar_tool.report import render_tables
from voyage.lexer.dfa_export import write_dfa_report
from voyage.parser.bnf_export import write_bnf_report
from voyage.report import write_report
from voyage.ui.export import ExportOptions, export_compilation
from voyage.opt.techniques import OPT_ONLY, unknown_names
from voyage.ui.server import DEFAULT_HOST, DEFAULT_PORT, default_port, serve

ROOT = Path(__file__).resolve().parent
REPORT_DIR = ROOT / "docs" / "report"

GRAMMAR_METHODS = ["ll1", "lr0", "slr", "clr", "lalr", "all"]
DEFAULT_REGISTERS = 4
# Two registers are the fewest that let a binary operation `x = y op z` keep both
# operands in registers; getReg spills to memory when it runs out.
MIN_REGISTERS = 2

EXAMPLES = """\
examples:
  python voy.py examples/sample.voy < examples/sample.in
  python voy.py examples/sample.voy --tokens --ast
  python voy.py examples/showcase_opt.voy --opt
  python voy.py --tables G1 --method slr
  python voy.py examples/sample.voy --json < examples/sample.in
  python voy.py --automaton G1 --method lr0
  python voy.py --ui
  python voy.py --report
"""


class VoyArgumentParser(argparse.ArgumentParser):
    """argparse exits with code 2 on bad arguments; Voyage uses 64 (usage error)
    for every command-line problem, so this override only changes the exit code."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = VoyArgumentParser(
        prog="voy",
        description="Voyage compiler. Compiles a .voy program and runs it on the Voyage VM.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("source", nargs="?", help="the Voyage program to compile (.voy)")

    shows = parser.add_argument_group("output sections (printed in this order)")
    shows.add_argument("--tokens", action="store_true", help="token table: kind, lexeme, line, col")
    shows.add_argument("--trace", action="store_true", help="shift-reduce parse trace")
    shows.add_argument("--ast", action="store_true",
                       help="syntax tree in the lecture style (assign, uminus, call, ...)")
    shows.add_argument("--ast-detail", action="store_true", dest="ast_detail",
                       help="the detailed AST with node classes and positions")
    shows.add_argument("--symbols", action="store_true",
                       help="one symbol table per scope (Lecture 10 attributes)")
    shows.add_argument("--log", action="store_true",
                       help="with --symbols: the insert/lookup/set/reset operations")
    shows.add_argument("--symbols-detail", action="store_true", dest="symbols_detail",
                       help="every symbol table with scope nesting (detailed listing)")
    shows.add_argument("--dag", action="store_true", help="DAG of each expression statement")
    shows.add_argument("--sdd", action="store_true", help="annotated parse trees (S- and L-attributed)")
    shows.add_argument("--tac", action="store_true",
                       help="unoptimized three-address code in the lecture style")
    shows.add_argument("--tac-detail", action="store_true", dest="tac_detail",
                       help="numbered TAC with begin/end, alloc, read and print")
    shows.add_argument("--quads", action="store_true", help="the TAC as quadruples")
    shows.add_argument("--triples", action="store_true", help="the TAC as triples")
    shows.add_argument("--indirect", action="store_true", help="the TAC as indirect triples")
    shows.add_argument("--sdt", action="store_true",
                       help="translation of each statement with E.place and E.code")
    shows.add_argument("--opt", action="store_true",
                       help="the optimizer in the lecture model: control flow analysis, data "
                            "flow analysis, transformations, result")
    shows.add_argument("--opt-detail", action="store_true", dest="opt_detail",
                       help="TAC before/after each optimization pass (detailed)")
    shows.add_argument("--opt-only", metavar="PASSES", dest="opt_only",
                       help="run only these techniques, once each, and show --opt: "
                            "flow, fold, constprop, copyprop, algebraic, strength, cse, dce, "
                            "unreachable, licm, iv, ivelim (comma-separated)")
    shows.add_argument("--cfg", action="store_true", help="basic blocks and control-flow graph")
    shows.add_argument("--asm", action="store_true", help="target code with costs")
    shows.add_argument("--run", action="store_true", help="execute on the VM (the default)")
    shows.add_argument("--json", action="store_true",
                       help="every phase as one JSON object (instead of the sections)")

    options = parser.add_argument_group("code generation options")
    options.add_argument("--no-opt", action="store_true", dest="no_opt",
                         help="skip the optimizer (Phase 6)")
    options.add_argument("--regs", type=int, default=None, metavar="N",
                         help=f"number of general registers (default {DEFAULT_REGISTERS})")

    tools = parser.add_argument_group("tool mode (no source file)")
    tools.add_argument("--tables", metavar="GRAMMAR",
                       help="parsing tables for a demo grammar (G1..G5, VOY)")
    tools.add_argument("--method", choices=GRAMMAR_METHODS, default=None,
                       help="method for --tables (default: all) or --automaton "
                            "(lr0, slr, clr, lalr; default: all four)")
    tools.add_argument("--bnf", action="store_true", help="write docs/report/grammar.bnf")
    tools.add_argument("--dfa", action="store_true", help="write DFA diagrams to docs/report/dfa/")
    tools.add_argument("--automaton", metavar="GRAMMAR",
                       help="draw LR automata of a demo grammar to docs/report/automata/")
    tools.add_argument("--report", action="store_true", help="regenerate every report artifact")
    tools.add_argument("--ui", action="store_true",
                       help=f"start the browser interface (server on {DEFAULT_HOST} unless --host)")
    tools.add_argument("--host", default=None, metavar="H",
                       help=f"address for --ui to listen on (default {DEFAULT_HOST}; "
                            "0.0.0.0 for a deployed server)")
    tools.add_argument("--port", type=int, default=None, metavar="N",
                       help="port for --ui (default: the PORT environment variable, "
                            f"else {DEFAULT_PORT})")
    return parser


def opt_only_names(args: argparse.Namespace) -> list[str] | None:
    """The technique names of `--opt-only a,b` (None without the flag)."""
    if args.opt_only is None:
        return None
    return [name.strip() for name in args.opt_only.split(",") if name.strip()]


def explicit_sections(args: argparse.Namespace) -> list[str]:
    """The section flags given on the command line, in pipeline order."""
    given = {
        "tokens": args.tokens, "trace": args.trace, "ast": args.ast,
        "ast-detail": args.ast_detail, "symbols-detail": args.symbols_detail,
        "symbols": args.symbols, "dag": args.dag, "sdd": args.sdd,
        "tac": args.tac, "tac-detail": args.tac_detail, "quads": args.quads,
        "triples": args.triples, "indirect": args.indirect, "sdt": args.sdt,
        "opt": args.opt or args.opt_only is not None, "opt-detail": args.opt_detail,
        "cfg": args.cfg,
        "asm": args.asm, "run": args.run,
    }
    return [section.name for section in SECTIONS if given[section.name]]


def requested_sections(args: argparse.Namespace) -> list[str]:
    """Sections to print; a bare `voy prog.voy` means `--run`."""
    sections = explicit_sections(args)
    if not sections:
        return ["run"]
    return sections


def tool_modes(args: argparse.Namespace) -> list[str]:
    """The tool flags given, in the fixed order they run."""
    given = [
        ("dfa", args.dfa),
        ("bnf", args.bnf),
        ("tables", args.tables is not None),
        ("automaton", args.automaton is not None),
        ("report", args.report),
        ("ui", args.ui),
    ]
    return [name for name, is_given in given if is_given]


def check_combination(args: argparse.Namespace) -> str | None:
    """Return a message describing the first invalid flag combination, or None."""
    tools = tool_modes(args)
    sections = explicit_sections(args)
    program_flags = [f"--{name}" for name in sections]
    if args.json:
        program_flags.append("--json")
    if args.no_opt:
        program_flags.append("--no-opt")
    if args.opt_only is not None:
        program_flags.append("--opt-only")
    if args.regs is not None:
        program_flags.append("--regs")

    if args.port is not None and not args.ui:
        return "--port only works together with --ui"
    if args.host is not None and not args.ui:
        return "--host only works together with --ui"
    if args.host is not None and not args.host.strip():
        return "--host needs an address, e.g. 127.0.0.1 or 0.0.0.0"
    if args.port is not None and not 1 <= args.port <= 65535:
        return f"--port needs a number from 1 to 65535, got {args.port}"
    if args.ui and len(tools) > 1:
        other = [name for name in tools if name != "ui"][0]
        return f"--ui runs on its own; remove --{other}"
    if tools and args.source is not None:
        return f"--{tools[0]} works without a source file; remove '{args.source}'"
    if tools and program_flags:
        return f"{program_flags[0]} needs a source program and cannot be combined with --{tools[0]}"
    if not tools and args.source is None:
        return "no source file given (try: python voy.py prog.voy, or --help)"
    if args.method is not None and args.tables is None and args.automaton is None:
        return "--method only works together with --tables GRAMMAR or --automaton GRAMMAR"
    if args.automaton is not None and args.method == "ll1":
        return "--automaton draws LR automata; use --method lr0, slr, clr or lalr"
    if args.log and not args.symbols:
        return "--log only works together with --symbols"
    # --opt-only also turns on the opt section, but with --json it only chooses passes.
    shown = [s for s in sections if not (s == "opt" and not args.opt)]
    if args.json and shown:
        return f"--json already contains every phase; remove --{shown[0]}"
    if args.opt_only is not None:
        names = opt_only_names(args)
        if not names:
            return "--opt-only needs at least one technique, e.g. --opt-only cse"
        unknown = unknown_names(names)
        if unknown:
            return (f"unknown technique '{unknown[0]}' for --opt-only; choose from "
                    f"{', '.join(OPT_ONLY)}")
    if (args.opt or args.opt_detail or args.opt_only is not None) and args.no_opt:
        return "--opt shows the optimizer and --no-opt skips it; use only one"
    if args.regs is not None and args.regs < MIN_REGISTERS:
        return f"--regs needs at least {MIN_REGISTERS} registers, got {args.regs}"
    return None


def unbuilt_messages(flag_stages: list[tuple[str, int]], built_stage: int) -> list[str]:
    """One message per flag whose stage is later than the last built stage."""
    return [
        f"voy: --{name} is not implemented until Stage {stage}"
        for name, stage in flag_stages
        if stage > built_stage
    ]


def print_written(paths: list[Path]) -> None:
    for path in paths:
        print(f"wrote {path.relative_to(ROOT).as_posix()}")


def ui_port(args: argparse.Namespace, environ: Mapping[str, str]) -> tuple[int, str | None]:
    """The port for --ui: --port if given (already checked), else the PORT environment
    variable (set by hosting platforms), else DEFAULT_PORT. Returns (port, error)."""
    if args.port is not None:
        return args.port, None
    try:
        port = default_port(environ)
    except ValueError:
        return 0, ("the PORT environment variable must be a whole number, "
                   f"got {environ['PORT']!r}")
    if not 1 <= port <= 65535:
        return 0, f"the PORT environment variable needs a number from 1 to 65535, got {port}"
    return port, None


def run_tool(name: str, args: argparse.Namespace) -> int:
    """Run one tool mode: --dfa, --bnf, --tables, --automaton, --report or --ui."""
    if name == "dfa":
        print_written(write_dfa_report(REPORT_DIR))
        return 0
    if name == "bnf":
        print_written(write_bnf_report(REPORT_DIR))
        return 0
    if name == "tables":
        if args.tables.upper() not in GRAMMAR_NAMES:
            print(f"voy: error: unknown grammar '{args.tables}'; choose one of "
                  f"{', '.join(GRAMMAR_NAMES)}", file=sys.stderr)
            return EXIT_USAGE
        method = "all" if args.method is None else args.method
        for line in render_tables(args.tables, method):
            print(line)
        return 0
    if name == "automaton":
        if args.automaton.upper() not in GRAMMAR_NAMES:
            print(f"voy: error: unknown grammar '{args.automaton}'; choose one of "
                  f"{', '.join(GRAMMAR_NAMES)}", file=sys.stderr)
            return EXIT_USAGE
        methods = AUTOMATON_METHODS
        if args.method is not None and args.method != "all":
            methods = [args.method]
        print_written(write_grammar_automata(args.automaton.upper(), methods, REPORT_DIR))
        return 0
    if name == "report":
        print_written(write_report(REPORT_DIR))
        return 0
    if name == "ui":
        port, error = ui_port(args, os.environ)
        if error is not None:
            print(f"voy: error: {error}", file=sys.stderr)
            return EXIT_USAGE
        return serve(port, host=args.host or DEFAULT_HOST)
    raise ValueError(f"unknown tool mode --{name}")


def run_tools(args: argparse.Namespace, tools: list[str]) -> int:
    messages = unbuilt_messages([(name, TOOL_STAGES[name]) for name in tools], BUILT_STAGE)
    if messages:
        for message in messages:
            print(message, file=sys.stderr)
        return EXIT_USAGE
    for name in tools:
        status = run_tool(name, args)
        if status != 0:
            return status
    return 0


def run_program(args: argparse.Namespace) -> int:
    sections = requested_sections(args)
    flag_stages = [(name, section_stage(name, "vm")) for name in sections]
    messages = unbuilt_messages(flag_stages, BUILT_STAGE)
    if messages:
        for message in messages:
            print(message, file=sys.stderr)
        return EXIT_USAGE
    try:
        source = Path(args.source).read_text(encoding="utf-8")
    except OSError as error:
        print(f"voy: error: cannot read '{args.source}': {error.strerror}", file=sys.stderr)
        return EXIT_NO_INPUT
    except UnicodeDecodeError:
        print(f"voy: error: '{args.source}' is not UTF-8 text", file=sys.stderr)
        return EXIT_NO_INPUT
    registers = DEFAULT_REGISTERS if args.regs is None else args.regs
    if args.json:
        options = ExportOptions(args.source, registers, not args.no_opt,
                                opt_only=opt_only_names(args))
        result = export_compilation(source, sys.stdin, options)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return result["exit_code"]
    request = Request(
        filename=args.source,
        source=source,
        sections=sections,
        optimize=not args.no_opt,
        registers=registers,
        symbol_log=args.log,
        opt_only=opt_only_names(args),
    )
    return compile_and_run(request, sys.stdin, sys.stdout, sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    problem = check_combination(args)
    if problem is not None:
        parser.print_usage(sys.stderr)
        print(f"voy: error: {problem}", file=sys.stderr)
        return EXIT_USAGE
    tools = tool_modes(args)
    if tools:
        return run_tools(args, tools)
    return run_program(args)


def use_utf8_console() -> None:
    """Report tables use symbols such as the precedence relations, which the Windows
    default console encoding cannot print; switch the standard streams to UTF-8."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")


if __name__ == "__main__":
    use_utf8_console()
    sys.exit(main())
