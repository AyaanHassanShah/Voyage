# 0. Index: every PDF requirement and where Voyage delivers it

This table maps each item of the course PDF (`docs/Semester Project.pdf`, Phases 1 to 7)
to the code that implements it, the command that shows it, and the report file that
documents it. All generated report files are rebuilt with `python voy.py --report`;
`docs/report/sample/` holds the output of every flag for `examples/sample.voy`.

Report chapters: `01_language.md`, `02_lexical.md`, `03_syntax.md`, `04_semantic.md`,
`05_tac.md`, `06_optimization.md`, `07_codegen.md`; plus `error_codes.md`, `grammar.bnf`,
`parser.out`, `dfa/`, `tables/` and `sample/`.

## Language design requirements and mandatory constructs

| PDF item | Where | Report |
|---|---|---|
| Language name, keywords, identifiers, data types, operators | `docs/SPEC.md` sections 1-5; `voyage/lexer/tokens.py` | 01 sections 1.1-1.5 |
| Conditional, looping, switch-case structures | SPEC section 6; `voyage/parser/grammar.py` | 01 section 1.4 |
| Function declaration and calling, arrays, input/output | SPEC section 6; `voyage/parser/grammar.py`, `voyage/parser/expr_rules.py` | 01 section 1.4 |
| Comments and delimiters | SPEC section 3; `voyage/lexer/dfa.py` | 01 section 1.2, 02 |
| Mandatory constructs (all eleven rows of the PDF table) | `examples/sample.voy` uses every one | 01, `sample/` |
| Acknowledgement of external tools (PLY) | `README.md` | `README.md` |

## Phase 1: Language specification and grammar design

| PDF item | Module | CLI | Report |
|---|---|---|---|
| Syntax and semantics | `docs/SPEC.md` | | 01 |
| Keywords, identifiers, literals, operators | `voyage/lexer/tokens.py` | `--tokens` | 01 sections 1.2, 1.5 |
| Data types and constructs | `voyage/semantic/types.py` | `--symbols` | 01 sections 1.3, 1.4 |
| BNF grammar | `voyage/parser/grammar.py`, `voyage/parser/bnf_export.py` | `--bnf` | 01 section 1.6, `grammar.bnf` |
| Operator precedence and associativity | `voyage/parser/expr_rules.py` | `--ast` | 01 section 1.5 |
| Ambiguities identified and resolved | `voyage/parser/grammar.py` (`end`, `elif`, casts) | `--ast` | 01 section 1.7, 03 section 3.6 |
| Chomsky classification | | | 01 section 1.8 |
| Compiler architecture | `voyage/driver.py`, `voyage/diagnostics.py` | every flag | 01 section 1.9 |

## Phase 2: Lexical analysis

| PDF item | Module | CLI | Report |
|---|---|---|---|
| Regular expressions for tokens | `voyage/lexer/dfa.py` (each DFA's regex) | `--dfa` | 02 section 2.1 |
| Finite state machines | `voyage/lexer/dfa.py`, `voyage/lexer/dfa_export.py` | `--dfa` | 02 section 2.3, `dfa/` |
| Tokens and lexemes | `voyage/lexer/scanner.py`, `voyage/lexer/tokens.py` | `--tokens` | 02 section 2.7, `sample/tokens.txt` |
| Recognizing keywords, identifiers, operators, literals | `voyage/lexer/scanner.py` (`_accept`, keyword table) | `--tokens` | 02 section 2.2 |
| Input buffering | `voyage/lexer/buffer.py` | | 02 section 2.5 |
| Lexical errors | `voyage/lexer/scanner.py` (`_report`) | any program | 02 section 2.6, `error_codes.md` |

## Phase 3: Syntax analysis

| PDF item | Module | CLI | Report |
|---|---|---|---|
| Recursive descent parsing | `voyage/grammar_tool/recursive_descent.py` | `--tables G1` | 03 section 3.5 |
| LL(1) parsing | `voyage/grammar_tool/ll1.py` | `--tables G1 --method ll1` | 03 section 3.4 |
| FIRST and FOLLOW sets | `voyage/grammar_tool/first_follow.py` | `--tables G1 --method ll1` | 03 section 3.4 |
| Left recursion elimination | `voyage/grammar_tool/transforms.py` | `--tables G1 --method ll1` | 03 section 3.2 |
| Left factoring | `voyage/grammar_tool/transforms.py` | `--tables G2 --method ll1` | 03 section 3.3 |
| Ambiguous grammars, dangling else | `voyage/parser/grammar.py`; test in `tests/test_parser.py` | `--ast` | 01 section 1.7, 03 section 3.6 |
| Operator precedence parsing | `voyage/grammar_tool/op_precedence.py` | `--tables G1` | 03 section 3.7 |
| Bottom-up shift-reduce parsing | `voyage/parser/trace.py`, `voyage/grammar_tool/lr_driver.py` | `--trace` | 03 section 3.8, `sample/trace.txt` |
| LR(0) | `voyage/grammar_tool/lr0.py` | `--tables G1 --method lr0` | 03 section 3.8 |
| SLR(1) | `voyage/grammar_tool/slr.py` | `--tables G3 --method slr` | 03 sections 3.8-3.9 |
| CLR(1) | `voyage/grammar_tool/clr.py` | `--tables G5 --method clr` | 03 section 3.10 |
| LALR(1) | `voyage/grammar_tool/lalr.py` | `--tables G4 --method lalr` | 03 sections 3.10-3.11 |
| Parsing table construction | `voyage/grammar_tool/lr_table.py`, `voyage/grammar_tool/render.py` | `--tables NAME` | `tables/`, `parser.out` |
| Parser implementation (YACC) | `voyage/parser/grammar.py` (PLY yacc), `voyage/parser/plyadapter.py` | `--ast` | 01 section 1.6, `parser.out` |
| Syntax errors detected and handled | `voyage/parser/grammar.py` (`p_error`, `error` productions) | any program | `error_codes.md` |
| IF, SWITCH, FOR, WHILE, DO-WHILE, functions | `voyage/parser/grammar.py`; `tests/test_parser.py` | `--ast` | `sample/ast.txt` |

## Phase 4: Syntax-directed translation and semantic analysis

| PDF item | Module | CLI | Report |
|---|---|---|---|
| Abstract syntax trees | `voyage/parser/ast.py`, `voyage/parser/ast_printer.py` | `--ast` | 04 section 4.1 |
| Directed acyclic graphs | `voyage/semantic/dag.py` | `--dag` | 04 section 4.1 |
| Syntax-directed definitions | `voyage/semantic/sdd.py` | `--sdd` | 04 section 4.2 |
| Syntax-directed translation schemes | `voyage/parser/grammar.py` (postfix actions) | `--ast` | 04 section 4.3 |
| S-attributed definition, attribute evaluation | `voyage/semantic/sdd.py` (`annotated_tree`) | `--sdd` | 04 section 4.4 |
| L-attributed definition | `voyage/semantic/sdd.py` (`array_initializer_steps`, `loop_label_steps`) | `--sdd` | 04 section 4.5 |
| Symbol tables and scope management | `voyage/semantic/symbols.py` | `--symbols` | 04 section 4.8 |
| Type checking | `voyage/semantic/expr_checker.py`, `voyage/semantic/checker.py` | any program | 04 sections 4.2, 4.6 |
| Type equivalence and type conversion | `voyage/semantic/types.py` | `--sdd` | 04 section 4.6 |
| Function arguments and return types | `voyage/semantic/expr_checker.py` (`check_call`), `voyage/semantic/returns.py` | any program | 04 sections 4.7, 4.9 |
| Undeclared and redeclared variables | `voyage/semantic/expr_checker.py` (`resolve_name`), `voyage/semantic/declarations.py` (`_declare`) | any program | 04 section 4.10, `error_codes.md` |
| Function/operator overloading, polymorphism | `voyage/semantic/expr_checker.py` (`_resolve_overload`), `voyage/semantic/declarations.py` (`mangle`) | `--symbols` | 04 section 4.7 |

## Phase 5: Intermediate code generation

| PDF item | Module | CLI | Report |
|---|---|---|---|
| Three-address code (quadruples) | `voyage/ir/tac.py` | `--tac` | 05 section 5.12, `sample/tac.txt` |
| Variable declarations | `voyage/ir/gen.py` (`var_decl`, `array_decl`) | `--tac` | 05 section 5.1 |
| Arithmetic expressions | `voyage/ir/gen_expr.py` (`into`) | `--tac` | 05 section 5.2 |
| IF-ELSE and nested conditions | `voyage/ir/gen.py` (`if_statement`), `voyage/ir/gen_expr.py` (`cond`) | `--tac` | 05 section 5.3 |
| SWITCH-CASE | `voyage/ir/gen.py` (`aim`) | `--tac` | 05 section 5.4 |
| FOR, WHILE, DO-WHILE loops | `voyage/ir/gen.py` (`for_loop`, `while_loop`, `do_while`, `times_loop`) | `--tac` | 05 sections 5.5-5.8 |
| Function definitions and calls | `voyage/ir/gen.py` (`function`), `voyage/ir/gen_expr.py` (`call`) | `--tac` | 05 section 5.9 |
| Array operations | `voyage/ir/gen_expr.py` (`element`) | `--tac` | 05 section 5.10 |
| (Checking the TAC) | `voyage/ir/tac_interp.py` | golden runner | 05 |

## Phase 6: Code optimization

| PDF item | Module | CLI | Report |
|---|---|---|---|
| Basic block identification | `voyage/opt/blocks.py` | `--cfg` | 06 section 6.1 |
| Control-flow graph construction | `voyage/opt/cfg.py` | `--cfg` (and `build/cfg.dot`) | 06 section 6.1 |
| DAG-based optimization | `voyage/opt/dag_opt.py` | `--opt` | 06 sections 6.3, 6.7 |
| Constant folding | `voyage/opt/passes/constant_folding.py` | `--opt` | 06 section 6.4 |
| Constant propagation | `voyage/opt/passes/constant_propagation.py` | `--opt` | 06 section 6.5 |
| Common subexpression elimination | `voyage/opt/passes/cse.py` | `--opt` | 06 section 6.8 |
| Dead-code elimination | `voyage/opt/passes/dead_code.py` | `--opt` | 06 section 6.9 |
| Copy propagation | `voyage/opt/passes/copy_propagation.py` | `--opt` | 06 section 6.6 |
| Loop optimization | `voyage/opt/passes/loops.py` | `--opt`, `--cfg` | 06 section 6.10 |
| Global optimization (data flow across the CFG) | `voyage/opt/dataflow.py` | `--opt` | 06 section 6.2 |
| Machine-dependent optimization | `voyage/backend/peephole.py` | `--asm` | 06 section 6.11, 07 section 7.6 |
| Comparison of original and optimized code | `voyage/opt/pipeline.py` (`format_optimization`, `statistics`) | `--opt` | 06 section 6.12, `sample/opt.txt` |

## Phase 7: Target code generation

| PDF item | Module | CLI | Report |
|---|---|---|---|
| Target instruction set | `voyage/backend/isa.py` | `--asm` | 07 section 7.1 |
| Instruction selection | `voyage/backend/select.py` | `--asm` | 07 section 7.3 |
| Instruction cost calculation | `voyage/backend/isa.py` (`cost`) | `--asm` | 07 section 7.2 |
| Register allocation | `voyage/backend/regalloc.py` | `--asm --regs N` | 07 section 7.4 |
| Assigning registers to temporary variables | `voyage/backend/regalloc.py` (`choose`, `result_register`) | `--asm --regs 2` | 07 section 7.4 |
| DAG-based code generation | `voyage/backend/dag_codegen.py` (Sethi-Ullman) | `--asm` | 07 section 7.5 |
| Executable or simulated target | `voyage/backend/vm.py`, `voyage/backend/codegen.py` | `--run` (default) | 07 section 7.8, `sample/run.txt` |
