"""The "every path lands" rule for missions with a result (SPEC section 7, Returns).

PDF phase: Phase 4 (validating function return types).
Concept: a conservative, syntax-directed check that every path reaches a return.

A statement list always lands if its last statement does. A `land` always lands. An `if`
lands if it has an `else` and every branch (each `if`/`elif` body and the `else` body)
always lands; an `aim` lands if it has a `miss` and every arm's body always lands. The
rule is applied recursively, so nested `if`s inside branches count. Loops never count,
because a loop body may run zero times. The rule is deliberately simple: a mission it
rejects might never really reach `end`, but the programmer can always add a final `land`.
"""

from voyage.parser import ast


def always_lands(body: list[ast.Stmt]) -> bool:
    if not body:
        return False
    return statement_lands(body[-1])


def statement_lands(statement: ast.Stmt) -> bool:
    if isinstance(statement, ast.Land):
        return True
    if isinstance(statement, ast.If):
        if statement.else_body is None:
            return False
        branches_land = all(always_lands(branch.body) for branch in statement.branches)
        return branches_land and always_lands(statement.else_body)
    if isinstance(statement, ast.Aim):
        has_miss = any(arm.kind == "miss" for arm in statement.arms)
        return has_miss and all(always_lands(arm.body) for arm in statement.arms)
    return False
