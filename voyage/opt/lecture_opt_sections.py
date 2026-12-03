"""Chapter 6 sections for Lectures 13-14: the Code Optimization Model, the leader rules on
the lecture's examples 1 and 2, the flow graph, and the DAG of a basic block (example 3).

PDF phase: Phase 6 (basic blocks, flow graph, DAG of a basic block).
Concept: presentation; every table and drawing comes from `control_flow.py`,
`control_flow_view.py` and `lecture_dag.py` run on the lecture examples written in Voyage.

The examples are kept here so that the report and `tests/test_lecture_opt.py` use the
same programs. Drawings are Mermaid: the flow graph as boxes with their statements and
as block names only (back edges dashed and labelled), and the block DAG with operators
in circles and the attached identifiers under the operator.
"""

from voyage.grammar_tool.automaton import mermaid_escape
from voyage.ir.tac_chapter import compile_to_tac
from voyage.opt.control_flow import ControlFlow, analyse
from voyage.opt.control_flow_view import (
    compact_graph, edges_text, format_boxes, format_leader_table, format_numbered,
    format_reasons, format_sentences,
)
from voyage.opt.lecture_dag import LectureDag, build_block_dag, format_block_dag
from voyage.opt.passes import flow_control

EXAMPLE_1 = ("launch\n  int a. int b. int c. int d. int e.\n"
             "  listen b. listen c. listen d. listen e.\n  a = b + c * d / e.\nhalt\n")
EXAMPLE_2 = ("launch\n  int i = 0.\n  int n = 10.\n  int a[10].\n  orbit while i <= n - 1\n"
             "    a[i] = i * i.\n    i = i + 1.\n  end\nhalt\n")
EXAMPLE_3 = ("launch\n  int a[21].\n  int b[21].\n  int pr = 0.\n  int i = 1.\n  orbit\n"
             "    pr = pr + a[i] * b[i].\n    i = i + 1.\n  again while i <= 20.\n"
             "  beam pr.\nhalt\n")

MODEL = ["```mermaid", "flowchart LR",
         '  code["Intermediate code"] --> optimizer',
         '  subgraph optimizer ["Code Optimizer"]',
         '    cfa["Control flow analysis"] --> dfa["Data flow analysis"]',
         '    dfa --> transform["Transformation"]', "  end",
         '  optimizer --> better["Optimized code"]', "```", ""]


def launch_quads(source: str, after_flow: bool = False):
    """`launch` of a lecture example, as generated or after the flow-of-control pass."""
    quads = compile_to_tac(source).function_named("launch").quads
    if after_flow:
        quads, _ = flow_control.run(quads)
    return quads


def loop_block(flow: ControlFlow):
    """The block of a do-while body: it ends in a branch back to its own first statement."""
    for b in flow.blocks:
        last = b.statements[-1]
        if last.kind == "branch" and last.target == b.statements[0].number:
            return b
    raise ValueError("no loop block")


def block(lines: list[str]) -> list[str]:
    return ["```"] + lines + ["```", ""]


def mermaid_flow_graph(flow: ControlFlow, with_statements: bool) -> list[str]:
    lines = ["```mermaid", "flowchart TD"]
    for b in flow.blocks:
        label = b.name
        if with_statements:
            label += "".join(f"<br/>({s.number}) {mermaid_escape(s.text)}" for s in b.statements)
        lines.append(f'  {b.name}["{label}"]')
    for source, target, back in flow.edges:
        arrow = ' -.->|"back edge"| ' if back else " --> "
        lines.append(f"  B{source}{arrow}B{target}")
    return lines + ["```", ""]


def mermaid_block_dag(dag: LectureDag) -> list[str]:
    lines = ["```mermaid", "flowchart TD"]
    for node in dag.nodes:
        if node.op == "leaf":
            text = node.text + ("<br/>" + ", ".join(node.labels) if node.labels else "")
            lines.append(f'  n{node.number}["{mermaid_escape(text)}"]')
        else:
            labels = "<br/>" + mermaid_escape(", ".join(node.labels)) if node.labels else ""
            lines.append(f'  n{node.number}(("{mermaid_escape(node.text)}{labels}"))')
    for node in dag.nodes:
        for child in node.children:
            lines.append(f"  n{node.number} --> n{child}")
    return lines + ["```", ""]


def analysis_section(flow: ControlFlow) -> list[str]:
    lines = ["Numbered three-address code:", ""] + block(format_numbered(flow.statements))
    lines += ["Leaders:", ""] + block(format_leader_table(flow))
    lines += format_reasons(flow) + [""] + format_sentences(flow) + [""]
    lines += ["Flow graph:", ""] + block(format_boxes(flow) + [edges_text(flow),
                                                              f"graph: {compact_graph(flow)}"])
    return lines + mermaid_flow_graph(flow, True) + mermaid_flow_graph(flow, False)


def model_section() -> list[str]:
    return ["**Lectures 13-14, the Code Optimization Model.** Code Optimizer = Control flow",
            "analysis → Data flow analysis → Transformation. `--opt` prints every function in",
            "these steps (`--opt-detail` keeps the pass-by-pass log).", ""] + MODEL


def basic_blocks_section() -> list[str]:
    lines = ["**Rules for identifying basic blocks.** A leader is the first statement of a",
              "block. Rule 1: the first statement is a leader. Rule 2: the target of a",
              "conditional or unconditional jump is a leader. Rule 3: the statement right after",
              "a jump is a leader (Voyage also counts a `return` as a jump here).", ""]
    example_1 = analyse(launch_quads(EXAMPLE_1))
    lines += ["*Example 1*, `a = b + c * d / e`: all statements are one basic block.", ""]
    lines += block(EXAMPLE_1.rstrip("\n").split("\n")) + block(format_numbered(example_1.statements))
    lines += format_sentences(example_1) + [""]
    lines += ["*Example 2*, the `while` loop over `a[i] = i * i`. As generated, the condition",
              "is `If i <= T1 goto` followed by a lone `goto` (one block more):", ""]
    lines += block(EXAMPLE_2.rstrip("\n").split("\n"))
    lines += analysis_section(analyse(launch_quads(EXAMPLE_2)))
    lines += ["After the flow-of-control pass (jump over jump), the lecture's form with",
              "`If i > T1 goto (12)` and four blocks:", ""]
    return lines + analysis_section(analyse(launch_quads(EXAMPLE_2, after_flow=True)))


def block_dag_section() -> list[str]:
    flow = analyse(launch_quads(EXAMPLE_3))
    loop = loop_block(flow)
    dag = build_block_dag(loop.statements)
    lines = ["**The DAG of a basic block** (Lecture 13): leaves are identifiers and constants",
             "(a name's value at block entry written `i₀`), interior nodes are operators, and",
             "each node carries the identifiers attached to it. An expression statement",
             "`x = y op z` and a unary expression `x = op y` find or make a node and attach",
             "x; a copy statement `x = y` only attaches x to y's node. A conditional jump is",
             "a node labelled with its target statement. *Example 3*:", ""]
    lines += block(EXAMPLE_3.rstrip("\n").split("\n"))
    lines += block(format_numbered(flow.statements))
    lines += block(format_block_dag(loop.name, dag))
    return lines + mermaid_block_dag(dag)
