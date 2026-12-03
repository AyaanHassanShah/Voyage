"""JSON-ready data for the front-end phases: tokens, parse trace, AST, symbols, DAGs.

PDF phase: Phases 2, 3 and 4 (presented in the browser interface and by `--json`).
Concept: no new algorithm; each function walks an artifact the compiler already built
(token list, LR trace, syntax tree, chained symbol tables, value-numbered DAGs).

Every function returns plain dicts, lists, strings, numbers and booleans, so the result
can go straight to `json.dumps`. Lists keep the compiler's own order (source order,
scope creation order, value numbers), so the JSON is the same on every run.
"""

import math

from voyage.lexer.tokens import Token, TokenKind
from voyage.parser import ast
from voyage.parser.ast_printer import Group, describe_node
from voyage.parser.syntax_tree import TreeNode, syntax_tree
from voyage.parser.trace import trace_steps
from voyage.semantic.dag import DAG_SDD_ROWS, DagBuilder, program_expressions
from voyage.semantic.symbol_view import COLUMNS, entry_fields, format_operations
from voyage.semantic.symbols import Scope, Symbol, SymbolTable

# A long program has thousands of parse steps; beyond this the player would be useless
# and the JSON large, so the trace is cut and marked as truncated.
MAX_TRACE_STEPS = 20_000


def json_value(value: object) -> object:
    """A token value as JSON can hold it (JSON has no infinity or NaN)."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def export_tokens(tokens: list[Token]) -> list[dict]:
    """One row per token, without the final EOF token."""
    return [{"kind": token.kind.value, "lexeme": token.lexeme,
             "value": json_value(token.value), "line": token.line, "col": token.col}
            for token in tokens if token.kind is not TokenKind.EOF]


def _step_kind(action: str) -> str:
    """"shift", "reduce", "accept" or "error" from the action text."""
    return action.split()[0]


def export_trace(tokens: list[Token]) -> dict:
    """The shift-reduce trace with full stacks: for each step the state stack, the
    symbol stack, the position of the next input token, the action and, for a
    reduction, the production (the player rebuilds the parse tree from these)."""
    steps = trace_steps(tokens)
    truncated = len(steps) > MAX_TRACE_STEPS
    rows = []
    for step in steps[:MAX_TRACE_STEPS]:
        production = None
        if step.body is not None:
            production = {"head": step.head, "body": step.body}
        rows.append({"states": step.states, "symbols": step.symbols,
                     "position": step.position, "action": step.action,
                     "kind": _step_kind(step.action), "production": production})
    lexemes = ["$" if t.kind is TokenKind.EOF else t.lexeme for t in tokens]
    return {"input": lexemes, "steps": rows, "truncated": truncated,
            "total_steps": len(steps)}


def export_parse_tree(tokens: list[Token]) -> dict | None:
    """The complete parse tree, built the way the LR parser builds it: replaying the
    shift-reduce steps, a shift adds a leaf for the token and a reduce by A -> X1..Xn puts
    a node A over the last n trees (an empty production gets an "eps" leaf). None when
    the parse did not reach accept."""
    lexemes = ["$" if t.kind is TokenKind.EOF else t.lexeme for t in tokens]
    trees: list[dict] = []
    for step in trace_steps(tokens):
        kind = _step_kind(step.action)
        if kind == "shift":
            trees.append({"label": lexemes[step.position], "children": []})
        elif kind == "reduce":
            count = len(step.body)
            children = [{"label": "eps", "children": []}]
            if count > 0:
                children = trees[len(trees) - count:]
                del trees[len(trees) - count:]
            trees.append({"label": step.head, "children": children})
        elif kind == "accept":
            return trees[-1] if trees else None
    return None


def export_ast(node: ast.Node) -> dict:
    """The tree as nested {label, line, col, type, children}. A role such as `body:`
    becomes a node of its own with `role` true, as `--ast` prints it."""
    label, children = describe_node(node)
    vtype = node.vtype if isinstance(node, ast.Expr) else None
    result = {"label": label, "line": node.line, "col": node.col,
              "type": None if vtype is None else str(vtype), "role": False,
              "children": []}
    for child in children:
        if isinstance(child, Group):
            result["children"].append({
                "label": child.label + ":", "line": 0, "col": 0, "type": None,
                "role": True, "children": [export_ast(grand) for grand in child.nodes]})
        else:
            result["children"].append(export_ast(child))
    return result


def _symbol_row(symbol: Symbol) -> dict:
    if symbol.kind == "builtin":
        type_text = "size(any[]) -> int"
    elif symbol.is_mission:
        type_text = symbol.signature()
    else:
        type_text = str(symbol.type)
        if symbol.array_size is not None:
            type_text += f" (size {symbol.array_size})"
    return {"name": symbol.name, "type": type_text, "kind": symbol.kind,
            "line": symbol.line, "level": symbol.level, "ir": symbol.ir_name,
            "entry": entry_fields(symbol)}


def _scope_node(scope: Scope) -> dict:
    symbols = [_symbol_row(s) for entries in scope.symbols.values() for s in entries]
    return {"number": scope.number, "name": f"scope {scope.number}: {scope.kind}",
            "title": f"Scope {scope.number}: {scope.title}",
            "kind": scope.kind, "level": scope.level, "line": scope.line,
            "symbols": symbols, "children": []}


def export_symbols(table: SymbolTable) -> dict:
    """The scopes as a tree: each scope lists its symbols (with the Lecture 10 entry
    attributes) and its inner scopes; the root also carries the column names and the
    operations log. A scope's parent is always created before it, so one pass in
    creation order works."""
    nodes: dict[int, dict] = {}
    root: dict = {}
    for scope in table.all_scopes:
        node = _scope_node(scope)
        nodes[scope.number] = node
        if scope.parent is None:
            root = node
        else:
            nodes[scope.parent]["children"].append(node)
    root["columns"] = list(COLUMNS)
    root["log"] = format_operations(table)
    return root


def export_tree(node: TreeNode) -> dict:
    """A lecture-style syntax tree (`syntax_tree.py`) as nested dictionaries."""
    return {"label": node.label, "line": node.line, "col": node.col, "kind": node.kind,
            "children": [export_tree(child) for child in node.children]}


def export_dags(program: ast.Program) -> list[dict]:
    """One DAG per non-trivial expression: nodes (value number, label, number of
    parents) and edges from each operator node to its operands, in operand order."""
    dags = []
    for heading, expr in program_expressions(program):
        builder = DagBuilder()
        root = builder.build(expr)
        counts = builder.parent_counts()
        nodes = [{"id": f"n{n.number}", "number": n.number, "label": n.label,
                  "operator": n.operator, "leaf_kind": n.leaf_kind,
                  "leaf_value": n.leaf_value, "entry": n.entry,
                  "parents": counts[n.number], "shared": counts[n.number] >= 2,
                  "root": n.number == root} for n in builder.nodes]
        edges = [{"source": f"n{n.number}", "target": f"n{child}", "position": position}
                 for n in builder.nodes for position, child in enumerate(n.children)]
        dags.append({"heading": heading, "root": f"n{root}", "nodes": nodes,
                     "edges": edges, "steps": builder.step_lines(),
                     "array": builder.array_rows(),
                     "tree": export_tree(syntax_tree(expr))})
    return dags


def export_dag_sdd() -> list[dict]:
    """The Lecture 10 SDD for building DAGs (shown above the DAGs in the interface)."""
    return [{"production": production, "rule": rule} for production, rule in DAG_SDD_ROWS]
