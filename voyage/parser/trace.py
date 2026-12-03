"""Shift-reduce trace of the LALR(1) parse, driven by PLY's own tables (`--trace`).

PDF phase: Phase 3 (bottom-up shift-reduce parsing).
Concept: the LR parsing algorithm (Dragon Book 4.6.3, Algorithm 4.44) with a stack of
states and grammar symbols, and the ACTION and GOTO tables.

This module runs its own copy of the LR driver loop over the ACTION/GOTO tables PLY
built for the real parser, recording each step: the stack (states interleaved with
symbols), the remaining input, and the action (shift to a state, reduce by a
production, accept, or error). Like PLY, a state whose only action is one reduction
("defaulted state") reduces without looking at the next token. The AST itself comes
from PLY's own parse; the trace exists to show how the parser works.
"""

from dataclasses import dataclass

from voyage.lexer.tokens import Token, TokenKind
from voyage.parser.grammar import get_parser
from voyage.parser.plyadapter import END_MARKER

MAX_STACK_ITEMS = 21   # states and symbols shown; older entries are replaced by "..."
MAX_INPUT_TOKENS = 6


@dataclass
class TraceRow:
    step: int
    stack: str
    remaining: str
    action: str


def _terminal_name(token: Token) -> str:
    if token.kind is TokenKind.EOF:
        return END_MARKER
    return token.kind.value


def _show_stack(states: list[int], symbols: list[str]) -> str:
    items = [str(states[0])]
    for symbol, state in zip(symbols, states[1:]):
        items.append(symbol)
        items.append(str(state))
    if len(items) > MAX_STACK_ITEMS:
        items = ["..."] + items[-(MAX_STACK_ITEMS - 1):]
    return " ".join(items)


def _show_input(tokens: list[Token], position: int) -> str:
    shown = []
    for token in tokens[position:position + MAX_INPUT_TOKENS]:
        shown.append("$" if token.kind is TokenKind.EOF else token.lexeme)
    if position + MAX_INPUT_TOKENS < len(tokens):
        shown.append("...")
    return " ".join(shown)


@dataclass
class TraceStep:
    """One step with the full stacks, before its action is applied (used by the browser
    interface's step-through player; `trace_parse` turns these into printed rows)."""

    states: list[int]
    symbols: list[str]
    position: int                 # index of the next input token
    action: str
    head: str = ""                # reductions: the production's head and body
    body: list[str] | None = None


def _production_body(text: str) -> list[str]:
    """The body of a PLY production from its text `head -> X Y` (`head -> <empty>`)."""
    right = text.partition("->")[2].split()
    return [] if right == ["<empty>"] else right


def trace_steps(tokens: list[Token]) -> list[TraceStep]:
    """Run the LR algorithm on `tokens` (ending with EOF) and record every step."""
    lr = get_parser().lr
    states = [0]
    symbols: list[str] = []
    position = 0
    steps: list[TraceStep] = []
    while True:
        state = states[-1]
        lookahead = tokens[position]
        if state in lr.defaulted_states:
            action = lr.defaulted_states[state]
        else:
            action = lr.action[state].get(_terminal_name(lookahead))
        step = TraceStep(list(states), list(symbols), position, "")
        steps.append(step)
        if action is None:
            step.action = "error"
            return steps
        if action > 0:
            step.action = f"shift {action}"
            symbols.append(lookahead.lexeme)
            states.append(action)
            position += 1
        elif action < 0:
            production = lr.productions[-action]
            step.action = f"reduce by {production.str}"
            step.head = production.name
            step.body = _production_body(production.str)
            if production.len > 0:
                del states[-production.len:]
                del symbols[-production.len:]
            states.append(lr.goto[states[-1]][production.name])
            symbols.append(production.name)
        else:
            step.action = "accept"
            return steps


def trace_parse(tokens: list[Token]) -> list[TraceRow]:
    """The steps of `trace_steps` as printable rows (stack and input shortened)."""
    return [TraceRow(number, _show_stack(step.states, step.symbols),
                     _show_input(tokens, step.position), step.action)
            for number, step in enumerate(trace_steps(tokens), start=1)]


def format_trace(tokens: list[Token]) -> list[str]:
    """The `--trace` table: step, stack, remaining input, action, in aligned columns."""
    rows = trace_parse(tokens)
    header = ("STEP", "STACK", "INPUT", "ACTION")
    table = [header] + [(str(r.step), r.stack, r.remaining, r.action) for r in rows]
    step_width = max(len(cells[0]) for cells in table)
    stack_width = max(len(cells[1]) for cells in table)
    input_width = max(len(cells[2]) for cells in table)
    return [
        f"{step:>{step_width}}  {stack:<{stack_width}}  {remaining:<{input_width}}  {action}"
        for step, stack, remaining, action in table
    ]
