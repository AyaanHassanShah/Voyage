# Voyage: brag video plan

**Format:** landscape 1920×1080, 30 fps, 25.0 s (750 frames). **Tone:** polished: serious,
elegant, restrained, long holds, soft dips through the background between scenes.

## What it is

- **One sentence:** Voyage is a small, statically typed language with a space-mission
  theme, and a compiler written in Python that takes it through every phase of a
  compiler, from tokens to target code running on a simulated machine.
- **For whom:** a CS 4031 Compiler Construction project; the audience is engineers,
  instructors and classmates who know what a compiler is.
- **What sets it apart:** every phase is real and inspectable. The browser interface
  shows each phase's output for one program; the optimizer reports what it saved, and
  the target code shows the cost of every instruction.
- **Most impressive true claim:** the same `sum of squares` program goes from 19 TAC
  statements to 13 after optimization, then to 25 target instructions with a total cost
  of 46, and runs to print `sum of squares 55`.
- **Visual hook:** Voyage source code typing itself in, then a single line of light runs
  down from it, the path from source to execution.
- **Real UI shown:** the actual browser interface (`python voy.py --ui`), dark theme,
  running the demo program (AST tab and Optimization tab screenshots).
- **Share caption:** see share-copy.txt.

## Source material (all real, nothing invented)

Demo program `work/demo.voy` (input `5`), compiled with `python voy.py`:

- Run: `sum of squares 55`, exit code 0.
- `--tokens`: `LAUNCH launch`, `INT int`, `ID n`, `DOT .` …
- `--ast`: `assign` → `sum`, `+` → `sum`, `*` → `i`, `i`.
- `--symbols`: `n | int | integer | 4 bytes | Local (launch) | +0`.
- `--tac`: `T2 = i * i`, `T3 = sum + T2`, `if i <= T1 goto L2`, `goto L4`.
- `--opt`: jump over jump gives `if i > n goto L4`; copy propagation, local CSE (DAG)
  and dead code elimination also fire; TAC statements 19 → 13, executed on this input
  44 → 38.
- `--asm`: `MUL R0, R0, R0 cost 1 (1)`, peephole machine idiom `ADD R0, R0, #1 -> INC R0`,
  total cost 46 (before 47).
- UI screenshots: `work/shots/ui_ast.png`, `work/shots/ui_opt.png` (real interface).

No personal data: the README's names and student IDs are left out; only the project
name and course appear.

## Implemented stages shown (and only these)

Lexical analysis → Syntax analysis (LALR(1), PLY) → Semantic analysis (symbol tables,
type checking) → Three-address code → Code optimization → Target code (register
allocation, peephole) → Run on the VM.

## Visual identity

Taken from the project's own dark theme (`voyage/ui/static/style.css`): background
`#14171c`, panels `#1c2027`, text `#e3e7ee`, muted `#9aa5b4`, accent `#60a5fa`, good
`#4ade80`; syntax colors keyword `#c4b5fd`, type `#67e8f9`, string `#fbbf24`, number
`#93c5fd`, comment `#8b95a3`. Code in Consolas (the UI's mono stack); titles in Segoe UI
Semibold (Windows' system sans, as the UI uses). A faint grid and a single accent line
are the only decoration.

## Music

96 BPM (beat = 0.625 s), D minor, soft electric-piano pad over a muted kick on every
beat from bar 2, a low sub bass on the root, and a gentle shimmer swell into the
reveal and the closing. Every cut sits on a beat: 3.75 s, 7.5 s, 15.0 s, 21.25 s.
Effects (soft tick on each pipeline stage, low swell into scenes) are tuned to D and
mixed under the music.

## Storyboard (25.0 s)

| # | Time | Beats | Scene | On screen (readable text held ≥ 0.3 s/word) |
|---|---|---|---|---|
| 1 | 0.00–3.75 | 6 | **Hook: source in** | `demo.voy` types in line by line with the UI's syntax colors (camera slowly pushes in). At 2.2 s a line of light leaves the last line and runs down off frame. Caption, settled from 2.4 s: "Source code in." |
| 2 | 3.75–7.50 | 6 | **Reveal** | Dip through background. "Voyage" (large) + "a language and its compiler" (from 4.1 s). The real UI (AST tab) rises in behind at a slight tilt and settles flat. Small line: "CS 4031 Compiler Construction". |
| 3 | 7.50–15.00 | 12 | **The pipeline** | Seven stage cards appear left to right, one per beat from 8.125 s (0.625 s apart), joined by the accent line. Each card: stage name + one real artifact line: Lexical analysis `ID n · DOT .`; Syntax analysis `LALR(1) parse → AST`; Semantic analysis `n : int, +0`; Three-address code `T2 = i * i`; Optimization `19 → 13 statements`; Target code `INC R0 · cost 1`; Run (VM) `sum of squares 55`. All cards stay; the full strip holds from 11.9 s to 15.0 s. |
| 4 | 15.00–21.25 | 10 | **One program, all the way** | Split: left the source; right the real Optimization tab (original vs optimized TAC, removed lines struck through) slides in (15.0–18.1). Then the right side becomes the real target code lines with their costs (`MUL R0, R0, R0  cost 1 (1)`, `INC R0  cost 1 (1)`, `total cost: 46`), and a terminal line prints `sum of squares 55` with `exit code 0` (from 19.0). |
| 5 | 21.25–25.00 | 6 | **Close** | "Voyage" + statement: "Every phase of a compiler. Built, tested, explained." Footer: "Lexer · Parser · Semantics · TAC · Optimizer · Target code · VM". Hold to the end. |

Poster frame: the full pipeline strip at 14.4 s (all seven cards settled).

## Readability checks

- "Source code in." (3 words) visible 2.4–3.6 s.
- Pipeline: each card's two short lines are on screen from its entry to 15.0 s (the first
  for 6.9 s, the last for 3.1 s).
- Closing statement (8 words) settled from 22.0 s to 25.0 s.

## Extended cut (brag.mp4, 55.0 s, 1650 frames)

Requested: a complete demo that shows every phase, including the parser, AST, symbol
tables and DAG. The 25 s cut is kept as `brag-25s.mp4`. Scenes 1-3 are unchanged; the old
scene 4 (optimization split) is replaced by a tour of the real interface, 7 beats
(4.375 s) per stop so every caption stays readable, all screenshots taken at 2x:

| Time | Stop | Real material |
|---|---|---|
| 15.000–19.375 | 01 Lexical analysis: Tokens | Tokens tab, demo.voy |
| 19.375–23.750 | 02 Syntax analysis: Parse tree | Parse tab (fitted), the complete LALR(1) parse tree |
| 23.750–28.125 | 02 Syntax analysis: Abstract syntax tree | AST tab |
| 28.125–32.500 | 03 Semantic analysis: Symbol tables | Symbols tab, scopes 0-2 |
| 32.500–36.875 | 03 Semantic analysis: Expression DAG | DAG tab of `work/dag.voy` (`a = b * -c + b * -c`, output `-12` for 3, 2): node 4 has 2 parents |
| 36.875–41.250 | 04 Three-address code: Quadruples | TAC tab, Quadruples view |
| 41.250–45.625 | 05 Code optimization: Optimized TAC | Optimization tab, 19 → 13 statements |
| 45.625–50.625 | Target code and run | `--asm` lines with cost breakdowns, `INC R0`, `sum of squares 55` |
| 50.625–55.000 | Close | as before |

Music: the same 96 BPM piece extended to 55 s, with a pluck on every tour stop (every 7
beats from 15 s), on the run output (46.875 s) and on the closing title (51.25 s).

## Parser state diagrams added (brag.mp4, 64.0 s, 1920 frames)

Two tour stops after the parse tree, from the interface's Tables tab
(`work/shoot_automata.js`, real summaries printed by the tab):

| Time | Stop | Real material |
|---|---|---|
| 23.750–28.125 | 02 Syntax analysis: LR(0) automaton | G1 (E → E + T \| T, T → T * F \| F, F → ( E ) \| id): "LR(0): 12 states, 2 conflict(s)", conflict states I2 and I9 in red |
| 28.125–32.500 | 02 Syntax analysis: CLR(1) → LALR(1) | G5: "CLR(1): 10 states" beside "LALR(1): 7 states … merged: I3 + I6, I4 + I7, I8 + I9" |

The rest of the tour moves 8.75 s later: target code and run 54.375–59.375, close
59.375–64.0. Music extended to 64 s with a pluck on each of the 9 tour stops. The vignette
was softened so it no longer greys the white automaton canvases.
