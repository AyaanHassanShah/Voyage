"""Voyage compiler package.

PDF phase: all (this package holds every phase of the compiler).
Concept: the phase structure of a compiler (Dragon Book, chapter 1.2).

The package is split by phase: lexer (Phase 2), parser (Phases 1 and 3), grammar_tool
(Phase 3 demonstrations), semantic (Phase 4), ir (Phase 5), opt (Phase 6) and backend
(Phase 7). `driver.py` runs the phases in order and `diagnostics.py` is shared by all.
"""

__version__ = "1.1.0"

# The last build stage that is finished (8 = the PDF is complete; 9 = the browser
# interface; 10 and 11 = the course lecture formats; all extras).
# During development the CLI used it to say "not implemented
# until Stage N" for flags of stages not built yet.
BUILT_STAGE = 12
