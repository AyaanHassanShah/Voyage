"""Chapter 4 sections in the course's lecture formats: symbol table (Lecture 10), syntax
tree (Lecture 11) and DAG construction (Lecture 10), with Mermaid drawings.

PDF phase: Phase 4 (symbol tables, abstract syntax trees, DAGs).
Concept: presentation; every table, tree and step list is produced by running the
real checker, `syntax_tree.py` and the value-numbering `DagBuilder`.

Each function returns markdown lines. Trees are drawn as Mermaid flowcharts (top-down,
rounded boxes); a DAG is drawn next to the syntax tree of the same expression, with its
leaves as `id | a` records and a dashed pointer "to entry for a" to the symbol table.
"""

from voyage.diagnostics import DiagnosticBag
from voyage.grammar_tool.automaton import mermaid_escape
from voyage.lexer.scanner import scan
from voyage.parser import ast
from voyage.parser.grammar import parse_tokens
from voyage.parser.syntax_tree import TreeNode, format_syntax_tree, syntax_tree
from voyage.semantic.checker import check_program
from voyage.semantic.dag import DAG_SDD_ROWS, DagBuilder
from voyage.semantic.symbol_view import format_operations, format_symbol_tables
from voyage.semantic.symbols import SymbolTable
from voyage.semantic.type_sdt import format_type_rules, lecture_example_lines

LECTURE_TREE = "a = b * -c + b * -c"
LECTURE_DAG = "a + a * (b - c) + (b - c) * d"
FUNCTION_EXAMPLE = "mission int f(int a, int b)\n  int s = a + b.\n  land s.\nend\n"
LOG_EXAMPLE = ("int limit = 5.\nmission int add(int a, int b)\n  land a + b.\nend\n"
               "launch\n  beam add(limit, 2), zz.\nhalt\n")


def parse_program(source: str) -> ast.Program:
    """Parse (without checking) a program known to be syntactically correct."""
    bag = DiagnosticBag()
    program = parse_tokens(scan(source, bag), bag)
    if program is None or bag.has_errors():
        raise ValueError("lecture example does not parse: " + "; ".join(bag.format_all("ex")))
    return program


def parse_statement(text: str) -> ast.Stmt:
    return parse_program(f"launch\n  {text}.\nhalt\n").items[0].body[0]


def block(lines: list[str]) -> list[str]:
    return ["```"] + lines + ["```", ""]


# --- Mermaid drawings ---------------------------------------------------------------------

def mermaid_tree(root: TreeNode, prefix: str) -> list[str]:
    """Nodes `prefix1("label")` (rounded) and edges, numbered in preorder."""
    lines: list[str] = []
    count = 0

    def visit(node: TreeNode) -> str:
        nonlocal count
        count += 1
        name = f"{prefix}{count}"
        lines.append(f'    {name}("{mermaid_escape(node.label)}")')
        for child in node.children:
            lines.append(f"    {name} --> {visit(child)}")
        return name

    visit(root)
    return lines


def mermaid_dag(builder: DagBuilder, prefix: str) -> list[str]:
    """A DAG: leaves as `id | a` / `num | 4` records with a dashed pointer to the entry."""
    lines: list[str] = []
    entries: list[str] = []
    for node in builder.nodes:
        name = f"{prefix}{node.number}"
        if node.leaf_kind:
            label = f"{node.leaf_kind} | {node.leaf_value}"
            lines.append(f'    {name}["{mermaid_escape(label)}"]')
        else:
            lines.append(f'    {name}(("{mermaid_escape(node.operator)}"))')
        pointed = node.leaf_value if node.leaf_kind == "id" else node.entry
        if pointed:
            entry = f"{prefix}e_{pointed.replace('.', '_')}"
            if entry not in entries:
                entries.append(entry)
                lines.append(f'    {entry}[/"entry {mermaid_escape(pointed)}"/]')
            lines.append(f'    {name} -.->|"to entry for {mermaid_escape(pointed)}"| {entry}')
    for node in builder.nodes:
        for child in node.children:
            lines.append(f"    {prefix}{node.number} --> {prefix}{child}")
    return lines


def side_by_side(expr: ast.Expr) -> list[str]:
    """The syntax tree and the DAG of one expression in one Mermaid picture."""
    builder = DagBuilder()
    builder.build(expr)
    lines = ["```mermaid", "flowchart TD", '  subgraph tree ["Syntax tree"]']
    lines += mermaid_tree(syntax_tree(expr), "t")
    lines += ["  end", '  subgraph dag ["DAG"]'] + mermaid_dag(builder, "d") + ["  end"]
    shared = [f"d{node.number}" for node in builder.shared()]
    if shared:
        lines += ["  classDef shared fill:#fde68a,stroke:#b45309",
                  f"  class {','.join(shared)} shared"]
    return lines + ["```", ""]


# --- sections -----------------------------------------------------------------------------

def syntax_tree_section() -> list[str]:
    statement = parse_statement(LECTURE_TREE)
    tree = syntax_tree(statement)
    function = syntax_tree(parse_program(FUNCTION_EXAMPLE + "launch\nhalt\n").items[0])
    lines = ["**Lecture 11.** The syntax tree of `a := b * -c + b * -c` (in Voyage",
             f"`{LECTURE_TREE}.`), printed by `--ast`:", ""]
    lines += block(format_syntax_tree(tree))
    lines += ["```mermaid", "flowchart TD"] + mermaid_tree(tree, "n") + ["```", ""]
    lines += ["The lecture's \"High Level IR\" shape for a function: `function` with",
              "`ident f`, `paramlist` and `body`; the body holds `declist` and `stmtlist`.",
              "Identifiers are pointers to symbol-table entries. For", ""]
    lines += block(FUNCTION_EXAMPLE.rstrip("\n").split("\n"))
    lines += block(format_syntax_tree(function))
    lines += ["`--ast-detail` keeps the detailed form (node classes and positions).", ""]
    return lines


def dag_section(expr: ast.Expr) -> list[str]:
    builder = DagBuilder()
    builder.build(expr)
    lines = ["**Lecture 10.** The SDD that builds DAGs. The same rules build syntax trees;",
             "for a DAG, `Node` and `Leaf` first look for an identical node and return it.",
             "", "| Production | Semantic Rules |", "|---|---|"]
    lines += [f"| {_cell(production)} | {_cell(rule)} |" for production, rule in DAG_SDD_ROWS]
    lines += ["", f"The steps for `{LECTURE_DAG}` (`--dag` prints them for every",
              "expression of a program):", ""]
    lines += block(builder.step_lines())
    lines += ["The value-number array (one row per node; `to entry for x` is the pointer to",
              "x's symbol-table entry):", ""]
    lines += block(builder.array_lines())
    lines += ["The syntax tree and the DAG of the same expression; the shaded nodes are",
              "shared:", ""]
    return lines + side_by_side(expr)


def _cell(text: str) -> str:
    return "`" + text.replace("|", "\\|") + "`"


NEED_TABLE = [
    "| Name | Type | Size | Scope | Address |",
    "|---|---|---|---|---|",
    "| age | int | 4 bytes | Global | 1000 |",
    "| salary | float | 4 bytes | Global | 1004 |",
]

ENTRY_RULES = [
    "D → id : T       addtype(id.entry, T.type)",
    "T → char         T.type = char",
    "T → integer      T.type = int",
    "T → T1 *         T.type = pointer(T1.type)",
    "T → T1 [num]     T.type = array(0..num-1, T1.type)",
]

VOYAGE_RULES = [
    "D → type id .              addtype(id.entry, type)",
    "D → type id [num] .        addtype(id.entry, array(0..num-1, type))",
    "M → mission id ( P ) -> type",
    "                           addtype(id.entry, P.types → type)",
]


def symbol_table_section(table: SymbolTable) -> list[str]:
    log_bag = DiagnosticBag()
    log_table = check_program(parse_program(LOG_EXAMPLE), log_bag)
    lines = ["**Lecture 10, \"Need of Symbol Table\".** A symbol table stores what the",
             "compiler knows about each name:", ""] + NEED_TABLE + [
        "",
        "Attributes of an entry (\"Symbol Table Entries\"): Name, Type, Size, Dimension,",
        "Line of declaration, Line of usage, Address. Voyage adds the type expression, the",
        "scope and the IR name.",
        "",
        "Type expressions: the basic types `integer`, `real`, `char`, `boolean`, `string`,",
        "`void`, `type_error`; the constructors `array(I, T)` and functions `D → R` with",
        "products `T1 × T2` (`add(int, int) -> int` is `integer × integer → integer`).",
        "",
        "\"Rules for Symbol Table Entry\" (lecture) and Voyage's declarations in the same form:",
        "",
    ]
    lines += block(ENTRY_RULES) + block(VOYAGE_RULES)
    lines += [
        "**Operations.** A language without blocks needs `insert` and `lookup`; a",
        "block-structured one also needs `set` (a scope begins) and `reset` (it ends).",
        "Voyage's organization: a **hash table per scope** (a Python dict, O(1) lookup on",
        "average) on a **stack of scopes**. A linear list would be simplest but needs O(n)",
        "per lookup; a binary search tree gives O(log n) when balanced; a hash table such as",
        "`h(k) = k mod 10` spreads the names over buckets and is the usual choice.",
        "",
        "The operations performed while checking this program (`zz` is undeclared, so its",
        "lookup fails and S303 is reported):",
        "",
    ]
    lines += block(LOG_EXAMPLE.rstrip("\n").split("\n")) + block(format_operations(log_table))
    lines += ["The symbol tables of `examples/sample.voy` (`--symbols`); globals have static",
              "addresses from 1000, parameters and locals offsets in their mission's",
              "activation record:", ""]
    return lines + block(format_symbol_tables(table))


LECTURE_TYPE_RULES = [
    "| Type | Grammar Rule | Semantic Rules |",
    "|---|---|---|",
    "| Expressions | E → literal | E.type = char |",
    "| | E → num | E.type = integer |",
    "| | E → id | E.type = lookup(id.entry) |",
    "| | E → E1 mod E2 | E.type = if E1.type == integer and E2.type == integer then integer "
    "else type_error |",
    "| | E → E1 [ E2 ] | E.type = if E2.type == integer and E1.type == array(s, t) then t "
    "else type_error |",
    "| | E → * E1 | E.type = if E1.type == pointer(t) then t else type_error |",
    "| Statements | S → id := E | S.type = if id.type == E.type then void else type_error |",
    "| | S → if E then S1 | S.type = if E.type == boolean then S1.type else type_error |",
    "| | S → while E do S1 | S.type = if E.type == boolean then S1.type else type_error |",
    "| | S → S1 ; S2 | S.type = if S1.type == void and S2.type == void then void else "
    "type_error |",
    "| Functions | E → E1 ( E2 ) | E.type = if E2.type == s and E1.type == s → t then t else "
    "type_error |",
]


def type_checking_section(example: ast.Expr) -> list[str]:
    """Lecture 10's type checking SDT, Voyage's version, and `(8 + 8) == 8`."""
    lines = ["**Lecture 10.** Type checking as semantic rules that synthesize `E.type`:", ""]
    lines += LECTURE_TYPE_RULES + [
        "", "Voyage's checker in the same form (`--sdd` prints it; the lecture's names in",
        "brackets). The widening rule makes `int + real` a `real`:", ""]
    lines += block(format_type_rules())
    lines += ["The lecture's example `(8 + 8) == 8` has type `boolean`. The rules applied",
              "bottom-up, then the annotated tree:", ""]
    return lines + block(lecture_example_lines(example))
