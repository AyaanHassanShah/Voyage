"""JSON-ready data for the back-end phases: TAC, optimization, CFG and target code.

PDF phase: Phases 5, 6 and 7 (presented in the browser interface and by `--json`).
Concept: no new algorithm; it reads quadruples, the optimizer's pass log, flow graphs
with dominators and natural loops, and the target code with its cost model.

For the optimizer, each pass run is compared with the code before it (the original
function, or the previous run on the same function) using difflib's longest-matching-
blocks comparison, so the page can mark removed, changed and added instructions. Line
numbers in the change log refer to the code before the pass, as in `--opt`.
"""

import difflib

from voyage.backend.codegen import TargetFunction, TargetProgram, format_function_header
from voyage.backend.cost import cost_text, instruction_cost, total_cost
from voyage.ir.lecture_tac import (
    format_lecture_listing, function_title, indirect_rows, instructions, listing_lines,
    quadruple_rows, triple_rows,
)
from voyage.ir.sdt import SdtNode, node_label, program_items, to_tree
from voyage.ir.tac import Quad, TACFunction, TACProgram, format_listing
from voyage.opt.cfg import build_cfg
from voyage.opt.defuse import instruction_count
from voyage.opt.passes.loops import dominators, natural_loops
from voyage.opt.control_flow import analyse
from voyage.opt.control_flow_view import (
    compact_graph, edges_text, format_leader_table, format_numbered, format_reasons,
    format_sentences,
)
from voyage.opt.lecture_dag import build_block_dag, format_block_dag
from voyage.opt.dataflow_tables import data_flow_tables
from voyage.opt.induction_view import induction_tables
from voyage.opt.measure import Executed, function_statistics
from voyage.opt.opt_report import (
    control_flow_versions, format_lecture_optimization, uses_flow,
)
from voyage.opt.pipeline import OptimizationResult
from voyage.opt.techniques import OPT_ONLY
from voyage.opt.transform_report import technique_cards
from voyage.parser import ast
from voyage.parser.syntax_tree import format_syntax_tree


def _text_or_empty(operand: object) -> str:
    return "" if operand is None else str(operand)


def quad_rows(quads: list[Quad]) -> list[dict]:
    """Numbered instructions with their quadruple fields (op, arg1, arg2, result)."""
    return [{"n": number, "text": quad.text(), "op": quad.op,
             "arg1": _text_or_empty(quad.arg1), "arg2": _text_or_empty(quad.arg2),
             "result": _text_or_empty(quad.result), "line": quad.line}
            for number, quad in enumerate(quads, start=1)]


def _function_data(func: TACFunction) -> dict:
    return {"name": func.name, "header": func.header(), "quads": quad_rows(func.quads)}


def _tables(title: str, quads: list[Quad]) -> dict:
    shown = instructions(quads)
    return {"title": title, "quadruples": quadruple_rows(shown),
            "triples": triple_rows(shown), "indirect": indirect_rows(shown)}


def _sdt_tree(node: SdtNode) -> dict:
    """An annotated SDT node for drawing: a short label, the full text as a tooltip."""
    if node.is_terminal or node.label in ("S", "D"):
        short = node.label
    else:
        short = node_label(node).split("  E.code")[0].replace("   ", " ")
    return {"label": short, "title": node_label(node),
            "children": [_sdt_tree(child) for child in node.children]}


def export_sdt(program: ast.Program) -> list[dict]:
    """The --sdt items, grouped by function."""
    groups = []
    for title, items in program_items(program):
        rows = []
        for item in items:
            row = {"heading": item.heading, "kind": item.kind, "steps": item.steps,
                   "attributes": item.attributes, "code": item.code,
                   "tree": None, "tree_lines": []}
            if item.tree is not None:
                row["tree"] = _sdt_tree(item.tree)
                row["tree_lines"] = format_syntax_tree(to_tree(item.tree))
            rows.append(row)
        groups.append({"title": title, "items": rows})
    return groups


def export_tac(program: TACProgram, tree: ast.Program) -> dict:
    """The lecture listing (`--tac`), the detailed listing, the quadruple rows of every
    function, its quadruples / triples / indirect triples tables, and the SDT items."""
    functions = [{"name": "global initialization", "header": "global initialization",
                  "quads": quad_rows(program.globals)}]
    functions += [_function_data(func) for func in program.functions]
    tables = []
    if instructions(program.globals):
        tables.append(_tables("global:", program.globals))
    tables += [_tables(function_title(func), func.quads) for func in program.functions]
    return {"listing": format_lecture_listing(program), "detail_listing": format_listing(program),
            "functions": functions, "tables": tables, "sdt": export_sdt(tree)}


def diff_rows(before: list[str], after: list[str]) -> list[dict]:
    """Line-by-line comparison: kind is "same", "removed", "changed" or "added"; the
    numbers are positions in the code before and after (None when absent)."""
    rows: list[dict] = []

    def add(kind: str, old: int | None, new: int | None) -> None:
        rows.append({"kind": kind,
                     "before": None if old is None else old + 1,
                     "after": None if new is None else new + 1,
                     "before_text": "" if old is None else before[old],
                     "after_text": "" if new is None else after[new]})

    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                add("same", i1 + offset, j1 + offset)
            continue
        # "replace": pair the lines up as changes; the rest are removals or additions.
        paired = min(i2 - i1, j2 - j1) if tag == "replace" else 0
        for offset in range(paired):
            add("changed", i1 + offset, j1 + offset)
        for old in range(i1 + paired, i2):
            add("removed", old, None)
        for new in range(j1 + paired, j2):
            add("added", None, new)
    return rows


def _texts(quads: list[Quad]) -> list[str]:
    return [quad.text() for quad in quads]


def _statements(quads: list[Quad]) -> list[str]:
    """The statements a reader compares (not the begin/end markers or allocations)."""
    return [quad.text() for quad in quads if quad.op not in ("begin", "end", "alloc")]


def comparison(result: OptimizationResult) -> list[dict]:
    """Per function, the original and the optimized statements side by side: the same
    statement on the same row, removed, changed and added rows marked (diff_rows)."""
    return [{"name": original.name, "header": original.header(),
             "rows": diff_rows(_statements(original.quads), _statements(optimized.quads))}
            for original, optimized in zip(result.original.functions, result.optimized.functions)]


def _dag_data(name: str, statements) -> dict:
    dag = build_block_dag(statements)
    nodes = [{"id": f"n{n.number}", "op": n.op, "text": n.text, "labels": n.labels,
              "notes": n.notes, "children": [f"n{c}" for c in n.children]} for n in dag.nodes]
    return {"block": name, "lines": format_block_dag(name, dag), "nodes": nodes}


def flow_data(title: str, quads: list[Quad]) -> dict:
    """Step 1 of `--opt` for one version of a function: numbered statements, leader
    table, reasons, block sentences, flow graph (blocks and edges) and block DAGs."""
    flow = analyse(quads)
    blocks = [{"name": b.name, "reachable": True,
               "instructions": [{"n": s.number, "text": s.text} for s in b.statements]}
              for b in flow.blocks]
    edges = [{"source": f"B{s}", "target": f"B{t}", "back": back} for s, t, back in flow.edges]
    dags = [_dag_data(b.name, b.statements) for b in flow.blocks if len(b.statements) > 1]
    return {"title": title, "numbered": format_numbered(flow.statements),
            "leader_table": format_leader_table(flow), "reasons": format_reasons(flow),
            "sentences": format_sentences(flow), "edges_text": edges_text(flow),
            "compact": compact_graph(flow), "blocks": blocks, "edges": edges, "dags": dags}


def function_steps(result: OptimizationResult, index: int, with_flow: bool) -> dict:
    """Steps 2-4 of `--opt` for one function: the data-flow and induction-variable
    tables, one card per technique, the optimized code and its statistics."""
    original = result.original.functions[index]
    base = control_flow_versions(original.quads, with_flow)[-1][1]
    cards = [{"pass": c.pass_name, "title": c.title, "chips": c.chips, "rows": c.rows,
              "notes": c.notes} for c in technique_cards(result, original.name)]
    return {"name": original.name, "title": function_title(original),
            "data_flow": data_flow_tables(base) + induction_tables(base),
            "techniques": cards,
            "result": listing_lines(instructions(result.optimized.functions[index].quads)),
            "statistics": function_statistics(result, index)}


def export_optimization(result: OptimizationResult, executed: Executed | None = None,
                        opt_only: list[str] | None = None) -> dict:
    """The original and optimized statements side by side, the four steps of every
    function (for `--json`), the passes chosen with `--opt-only` (null for
    all) and the names that can be chosen, every pass run that changed something (its
    change log, the code after it and a diff against the code before it), the original
    and optimized code, the statistics (with the executed counts when measured) and the
    `--opt` report."""
    current = {func.name: func.quads for func in result.original.functions}
    runs = []
    for run in result.runs:
        before = current[run.function]
        after = run.code_after.quads
        runs.append({"round": run.round, "pass": run.pass_name, "function": run.function,
                     "before_count": run.before, "after_count": run.after,
                     "changes": list(run.changes), "code_after": quad_rows(after),
                     "diff": diff_rows(_texts(before), _texts(after))})
        current[run.function] = after
    functions = []
    total_before = total_after = 0
    for original, optimized in zip(result.original.functions, result.optimized.functions):
        before = instruction_count(original.quads)
        after = instruction_count(optimized.quads)
        total_before += before
        total_after += after
        functions.append({"name": original.name, "before": before, "after": after})
    with_flow = uses_flow(result)
    control_flow = [{"name": f.name, "title": function_title(f),
                     "versions": [flow_data(title, quads)
                                  for title, quads in control_flow_versions(f.quads, with_flow)]}
                    for f in result.original.functions]
    count = len(result.original.functions)
    steps = [function_steps(result, i, with_flow) for i in range(count)]
    return {"comparison": comparison(result),
            "control_flow": control_flow, "steps": steps, "opt_only": opt_only,
            "techniques_available": list(OPT_ONLY),
            "original": [_function_data(f) for f in result.original.functions],
            "runs": runs,
            "optimized": [_function_data(f) for f in result.optimized.functions],
            "statistics": {"functions": functions,
                           "total": {"before": total_before, "after": total_after},
                           "executed": None if executed is None else
                           {"before": executed.before, "after": executed.after}},
            "report": format_lecture_optimization(result, executed)}


def _cfg_function(func: TACFunction) -> dict:
    cfg = build_cfg(func.quads)
    reachable = cfg.reachable()
    dom = dominators(cfg)
    blocks = []
    for block in cfg.blocks:
        rows = [{"n": block.start + offset + 1, "text": quad.text()}
                for offset, quad in enumerate(block.quads)]
        blocks.append({"name": block.name, "index": block.index,
                       "first": block.start + 1, "last": block.start + len(block.quads),
                       "reachable": block.index in reachable, "instructions": rows})
    edges = []
    for source, targets in enumerate(cfg.successors):
        for target in targets:
            # A back edge goes to a block that dominates its source (Dragon Book 9.6.4).
            back = source in reachable and target in dom[source]
            edges.append({"source": cfg.blocks[source].name,
                          "target": cfg.blocks[target].name, "back": back})
    loops = [{"header": cfg.blocks[loop.header].name,
              "blocks": [cfg.blocks[b].name for b in sorted(loop.body)]}
             for loop in natural_loops(cfg, dom)]
    return {"name": func.name, "header": func.header(), "blocks": blocks,
            "edges": edges, "loops": loops}


def export_cfg(program: TACProgram) -> list[dict]:
    """The flow graph of every function of the code that runs."""
    return [_cfg_function(func) for func in program.functions]


def _target_function(func: TargetFunction) -> dict:
    rows = [{"label": instr.is_label, "text": instr.text(), "op": instr.op,
             "operands": [operand.text for operand in instr.operands],
             "cost": instruction_cost(instr), "cost_text": cost_text(instr),
             "comment": instr.shown_comment, "source": instr.source}
            for instr in func.code]
    temporaries = [{"temporary": t.name, "register": t.registers, "live_range": t.live_range,
                    "spilled": t.spilled} for t in func.temporaries]
    return {"name": func.name, "header": format_function_header(func),
            "instructions": rows, "cost": total_cost(func.code),
            "selection": [{"tac": tac, "instructions": code} for tac, code in func.selection],
            "temporaries": temporaries}


def export_asm(before: TargetProgram, after: TargetProgram) -> dict:
    """Target code before and after peephole optimization, with costs and totals."""
    changes = [{"function": func.name, "change": change}
               for func in after.all_functions() for change in func.peephole_changes]
    return {"registers": after.registers,
            "before": {"functions": [_target_function(f) for f in before.all_functions()],
                       "total": before.cost()},
            "after": {"functions": [_target_function(f) for f in after.all_functions()],
                      "total": after.cost()},
            "peephole": changes, "saved": before.cost() - after.cost()}
