# Voyage: a programming language and its compiler

CS 4031 Compiler Construction, Final Semester Project
FAST NUCES, Faisalabad-Chiniot Campus

**Group members:** Syed Ayaan Hassan Shah: 23F-0711 | Muhammad Luqman: 23F-0640 | Sajjad Siddiqui: 23F-0620

Voyage is a small, statically typed language with a space-mission theme. Its compiler,
written in Python, goes through every phase of the course: lexical analysis, syntax analysis,
semantic analysis with syntax-directed translation, three-address code generation, code
optimization, and target code generation for a simulated machine. A browser interface shows
the output of every phase.

---

## 1. Requirements

- Python 3.10 or newer
- PLY 3.11 (the only external library)

## 2. Setup (Windows PowerShell)

```powershell
git clone https://github.com/AyaanHassanShah/Voyage.git
cd Voyage
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On Linux or macOS, activate with `source .venv/bin/activate` instead.

## 3. Running a program

```powershell
python voy.py examples\sample.voy
```

If the program reads input (`listen`), pipe its input file in. PowerShell has no `<`
redirection, so use:

```powershell
Get-Content examples\sample.in | python voy.py examples\sample.voy
```

The expected output of each sample is in the `.out` file next to it.

## 4. The browser interface

```powershell
python voy.py --ui
```

This opens a local page (127.0.0.1) where you write or load a Voyage program, type its
input, and press **Compile** or **Run**. Each tab shows the final result of one phase:

| Tab | Shows |
|---|---|
| Tokens | the token table (token, lexeme, line, column) |
| Parse | the complete parse tree |
| AST | the abstract syntax tree |
| Symbols | the symbol table of every scope |
| DAG | the DAG of each expression |
| SDT | the annotated syntax tree of each statement |
| TAC | three-address code, quadruples, triples, indirect triples |
| Optimization | original and optimized TAC side by side, and the flow graph |
| Target code | the final target code with instruction costs |
| Output | the program's output and exit code |

The **Registers** option sets how many registers the target machine has (default 4). With
fewer registers the code generator has to spill temporaries to memory, so the target code and
its cost change, but the program's output stays the same.

### Hosting the interface on a server

```powershell
python voy.py --ui --host 0.0.0.0
```

This listens on all addresses, takes the port from the `PORT` environment variable (or
`--port N`), and opens no browser. On Render, use the build command
`pip install -r requirements.txt` and the start command `python voy.py --ui --host 0.0.0.0`.


## 5. Showing a single phase on the command line

Add one or more flags after the file name. Each one prints that phase's output:

| Flag | Output |
|---|---|
| `--tokens` | token table (lexical analysis) |
| `--trace` | shift-reduce parse trace (syntax analysis) |
| `--ast` | syntax tree |
| `--symbols` | symbol tables (add `--log` for the insert/lookup/set/reset log) |
| `--dag` | DAG construction of each expression |
| `--sdd` | S- and L-attributed definitions and type checking |
| `--sdt` | annotated syntax trees with `E.place` / `E.code` |
| `--tac` | three-address code |
| `--quads`, `--triples`, `--indirect` | quadruples, triples, indirect triples |
| `--opt` | optimization: basic blocks, flow graph, data flow, each technique before/after |
| `--opt-only fold,cse,…` | apply only the listed optimization techniques |
| `--asm` | target code with costs and register assignment |
| `--regs N` | number of registers for code generation (default 4) |
| `--no-opt` | compile without the optimizer |
| `--json` | all phases as JSON |
| `--ui [--host H] [--port N]` | start the browser interface |

Example:

```powershell
Get-Content examples\sample.in | python voy.py examples\sample.voy --tac --opt --asm
```

Run `python voy.py --help` for the full list.

## 6. The report

The report is in `docs/report/`, one chapter per phase:

| File | Contents |
|---|---|
| `01_language.md` | language specification, BNF grammar, precedence, Chomsky classification, compiler architecture |
| `02_lexical.md` | regular expressions, DFAs, input buffering, lexical errors |
| `03_syntax.md` | recursive descent, LL(1), FIRST/FOLLOW, operator precedence, LR(0)/SLR/CLR/LALR tables, error handling |
| `04_semantic.md` | AST, DAG, SDD/SDT, symbol tables, type checking, overloading |
| `05_tac.md` | three-address code for every construct, quadruples/triples |
| `06_optimization.md` | basic blocks, flow graph, data flow, every optimization with before/after |
| `07_codegen.md` | instruction set, instruction selection, cost, register allocation, DAG-based code generation |
| `error_codes.md` | every compile-time and run-time error with an example |

`grammar.bnf`, `tables/`, `automata/`, `dfa/` and `sample/` hold the generated grammar,
parsing tables, automata diagrams, DFAs and sample outputs. To regenerate all of it:

```powershell
python voy.py --report
```

## 7. Sample programs

| Folder | Contents |
|---|---|
| `examples/` | `sample.voy` (every construct of the language), `showcase_opt.voy` (optimization showcase), `lecture_opt.voy` (the lecture's optimization examples) |
| `examples/valid/` | correct programs, each with its input (`.in`) and expected output (`.out`) |
| `examples/errors/` | one program per lexical, syntax, semantic and run-time error |
| `examples/edge/` | edge cases for the loop optimizations |

## 8. Errors and exit codes

| Code | Phase |
|---|---|
| `L1xx` | lexical errors |
| `P2xx` | syntax errors |
| `S3xx` | semantic errors |
| `R4xx` | run-time errors |

The exit code is 0 on success, 65 for a compile-time error and 70 for a run-time error.
A program can also end with its own exit code. All codes are listed in
`docs/report/error_codes.md`.

## 9. Folder structure

```
Voyage/
├── voy.py              entry point (command line and --ui)
├── requirements.txt    the one external library (PLY 3.11)
├── voyage/             the compiler
│   ├── lexer/          scanner with two-buffer input and DFAs
│   ├── parser/         PLY (LALR) parser, AST, grammar tool (LL(1), LR(0), SLR, CLR, LALR)
│   ├── semantic/       symbol tables, type checker, DAG, SDD
│   ├── ir/             three-address code, quadruples/triples, SDT, TAC interpreter
│   ├── opt/            basic blocks, flow graph, data flow, optimization passes
│   ├── backend/        instruction selection, register allocation, peephole, VM
│   └── ui/             browser interface
├── examples/           sample programs
└── docs/report/        the report
```

## 10. Acknowledgements

- **PLY 3.11** (Python Lex-Yacc) by David Beazley, used to build the LALR parser.
- **Python standard library**, used for everything else, including the browser
  interface's local server.
- Course material: CS 4031 lectures, and *Compilers: Principles, Techniques, and Tools*
  (Aho, Lam, Sethi, Ullman).
