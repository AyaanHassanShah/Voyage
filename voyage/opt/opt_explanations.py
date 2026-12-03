"""The explanation of every optimization pass, as chapter 6 prints it.

PDF phase: Phase 6 (code optimization: what each technique does).
Concept: presentation only; one paragraph per pass of `pipeline.PASSES`, keyed by the
pass name, in the lecture's words.
"""


EXPLANATIONS = {
    "flow of control: jump over jump":
        "A conditional jump to the label right after a `goto` is inverted to jump where the "
        "`goto` went: `if a <= b goto L2; goto L3; L2:` becomes `if a > b goto L3; L2:` "
        "(structure-preserving, as in the lecture's example 2, `If i > t1 goto (12)`).",
    "constant folding":
        "An instruction whose operands are all constants is computed at compile time, "
        "with Voyage's own run-time semantics; a conditional jump on constants becomes a "
        "`goto` or disappears. Divisions by zero are left for run time.",
    "constant propagation":
        "Reaching definitions tell which assignments can reach each use. If all of them "
        "assign the same constant, the use is replaced by that constant.",
    "copy propagation":
        "After a copy `x = y`, uses of x are replaced by y as long as the copy is "
        "available (neither x nor y changed on any path). The copy then often dies.",
    "DAG local optimization":
        "Each basic block is turned into a DAG by value numbering; an identical node that "
        "is already computed is reused (local common subexpression), constant nodes are "
        "folded, and assignments overwritten later in the block are dropped.",
    "common subexpression elimination":
        "Available expressions tell which `y op z` were computed on every path without "
        "y or z changing since. Such a recomputation becomes a copy of a new temporary "
        "that holds the value.",
    "algebraic simplification":
        "Identities on ints (`x + 0`, `x - 0`, `x * 0`, `x - x`) and on ints and reals "
        "(`x * 1`, `x / 1`), `- (- x)`, and constants brought together "
        "(`T1 = 1 + i; T2 = T1 + 1` becomes `T2 = 2 + i`). A division or modulo that could "
        "raise R402/R403 is never removed.",
    "strength reduction":
        "`x * 2` and `2 * x` become `x + x` (exact for ints and reals); other powers of two "
        "become shifts later, in the peephole optimizer.",
    "unreachable code elimination":
        "Blocks that cannot be reached from the entry are deleted (for example the branch "
        "of an `if` whose condition was folded), then `goto L` right before `L:`.",
    "dead-code elimination":
        "Live-variable analysis finds assignments whose value is never used, which are "
        "deleted unless they could raise an error or have a side effect.",
    "loop-invariant code motion":
        "Dominators give back edges and natural loops. An instruction whose operands are "
        "not assigned in the loop (or are themselves invariant) moves to a preheader block "
        "that runs once before the header; a copy such as `a = 5` moves too when its block "
        "dominates every loop exit. A division that could fail moves only when the loop "
        "surely reaches it in its first pass, so no error is raised that the original "
        "program would not raise.",
    "strength reduction of induction variables":
        "A derived induction variable `t = i * k` becomes a new temporary s with "
        "`s = i * k` in the preheader and `s = s + c*k` after each `i = i + c`. Instead of "
        "performing multiplication, the optimized code uses addition, which is faster.",
    "induction variable elimination":
        "When i is used only in its own update and the loop test (and in bound checks "
        "that cannot fail), and is dead after the loop, the test `i <= n` becomes "
        "`s <= k * n` and the update of i disappears.",
}
