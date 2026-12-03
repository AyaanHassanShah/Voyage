"""The browser interface and its data export (Stage 9, an extra beyond the PDF).

PDF phase: all (it shows the artifacts of Phases 2 to 7 side by side).
Concept: none of its own; every value comes from the compiler's phases unchanged.

`export.py` runs the pipeline once and turns every phase's artifact into JSON-ready data
(`python voy.py prog.voy --json`), using `export_front.py` (tokens, trace, AST, symbols,
DAGs) and `export_back.py` (TAC, optimization, CFG, target code). `grammar_data.py`
builds every table and the automaton for a demo grammar or one typed as text; the
automaton drawings themselves live in `voyage/grammar_tool/automaton*.py`.
"""
