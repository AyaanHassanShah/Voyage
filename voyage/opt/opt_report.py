"""`--opt` in the lecture's Code Optimization Model: Control flow analysis → Data flow
analysis → Transformation, then the result (Lectures 13-14).

PDF phase: Phase 6 (code optimization; comparison of original and optimized code).
Concept: the Code Optimization Model of the lectures (control flow analysis builds the
flow graph, data flow analysis follows scalar values along it, transformations improve
the code without changing its meaning); presentation only.

Per function: Step 1 numbers the TAC, finds the leaders and blocks, prints the flow graph
and the DAG of every block with more than one statement; when the flow-of-control pass
changes the code, the analysis is shown again "after flow-of-control optimization"
(that is the code the other passes work on). Step 2 names the data-flow analyses the
passes use (and the induction variables of every loop), Step 3 lists every transformation
that changed something, Step 4 prints the optimized code as in `--tac` and the
statistics. `--opt-detail` keeps the older, pass-by-pass listing
(`pipeline.format_optimization`).
"""

from voyage.ir.lecture_tac import function_title, instructions, listing_lines
from voyage.ir.tac import Quad
from voyage.opt.control_flow import ControlFlow, analyse
from voyage.opt.control_flow_view import control_flow_lines
from voyage.opt.dataflow_tables import data_flow_tables
from voyage.opt.induction_view import induction_tables
from voyage.opt.lecture_dag import build_block_dag, format_block_dag
from voyage.opt.passes import flow_control
from voyage.opt.measure import Executed, function_statistics, program_statistics
from voyage.opt.pipeline import FLOW_PASS, OptimizationResult
from voyage.opt.transform_report import technique_entries

DATA_FLOW_SENTENCE = ("Data flow analysis determines the flow of scalar values along the "
                      "flow graph; global optimizations use it to work across basic blocks.")
ANALYSES_NOTE = ("The tables are for the code after the flow-of-control pass, in the "
                 "optimizer's own blocks (a label also starts a block).")
AFTER_FLOW = "After flow-of-control optimization"


def block_dag_lines(flow: ControlFlow) -> list[str]:
    """The lecture DAG of every block with more than one statement."""
    lines: list[str] = []
    for block in flow.blocks:
        if len(block.statements) > 1:
            lines += format_block_dag(block.name, build_block_dag(block.statements))
    return lines or ["(every block has a single statement)"]


def analysis_lines(quads: list[Quad]) -> list[str]:
    flow = analyse(quads)
    return control_flow_lines(flow) + ["DAGs of the basic blocks:"] + \
        [f"  {line}" for line in block_dag_lines(flow)]


def control_flow_versions(quads: list[Quad],
                          with_flow: bool = True) -> list[tuple[str, list[Quad]]]:
    """(title, code): the TAC as generated and, if the flow-of-control pass runs
    (`with_flow`: it is not left out by --opt-only) and changes it, the TAC after that
    pass. The last version is the one the other passes start from."""
    versions = [("As generated", quads)]
    if not with_flow:
        return versions
    flowed, changes = flow_control.run(quads)
    if changes:
        versions.append((AFTER_FLOW, flowed))
    return versions


def uses_flow(result: OptimizationResult) -> bool:
    return result.only is None or FLOW_PASS in result.only


def _indent(lines: list[str], spaces: int) -> list[str]:
    return [(" " * spaces + line) if line else "" for line in lines]


def function_report(result: OptimizationResult, index: int) -> list[str]:
    original = result.original.functions[index]
    optimized = result.optimized.functions[index]
    versions = control_flow_versions(original.quads, uses_flow(result))
    lines = [function_title(original), "Step 1: Control flow analysis"]
    for title, quads in versions:
        lines += [f"  {title}"] + _indent(analysis_lines(quads), 4)
    lines += ["Step 2: Data flow analysis", f"  {DATA_FLOW_SENTENCE}", f"  {ANALYSES_NOTE}"]
    lines += _indent(data_flow_tables(versions[-1][1]), 2)
    lines += _indent(induction_tables(versions[-1][1]), 2)
    lines += ["Step 3: Transformations"]
    lines += _indent(technique_entries(result, original.name), 2)
    lines += ["Step 4: Result"]
    lines += _indent(listing_lines(instructions(optimized.quads)), 2)
    lines += _indent(function_statistics(result, index), 2)
    return lines


def format_lecture_optimization(result: OptimizationResult,
                                executed: Executed | None = None) -> list[str]:
    """The `--opt` section: every function in the four steps, then the program
    statistics (with the executed counts when the program was run)."""
    lines: list[str] = []
    for index in range(len(result.original.functions)):
        lines += function_report(result, index) + [""]
    return lines + ["Program statistics"] + program_statistics(result, executed)
