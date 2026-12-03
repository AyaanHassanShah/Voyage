"""The ACTION/GOTO table shared by the LR(0), SLR(1), CLR(1) and LALR(1) builders.

PDF phase: Phase 3 (LR parsing table construction).
Concept: LR parsing tables: ACTION[state, terminal] is shift j, reduce A -> b, accept or
error; GOTO[state, nonterminal] is a state (Dragon Book 4.6.3).

The four methods differ only in which item sets they use and on which terminals they
place reduce actions. A cell may receive more than one action; every such cell is a
conflict (shift/reduce or reduce/reduce) and is listed instead of being resolved, so the
demonstrations can show exactly where a method fails.
"""

from dataclasses import dataclass, field

from voyage.grammar_tool.grammar import END_MARKER, Grammar


@dataclass(frozen=True)
class Action:
    kind: str        # "shift", "reduce" or "accept"
    target: int = 0  # the state to shift to, or the production number to reduce by

    def short(self) -> str:
        if self.kind == "shift":
            return f"s{self.target}"
        if self.kind == "reduce":
            return f"r{self.target}"
        return "acc"


@dataclass
class Conflict:
    state: int
    symbol: str
    actions: list[Action]

    @property
    def kind(self) -> str:
        if any(action.kind == "shift" for action in self.actions):
            return "shift/reduce"
        return "reduce/reduce"


@dataclass
class LRTable:
    method: str              # "LR(0)", "SLR(1)", "CLR(1)" or "LALR(1)"
    grammar: Grammar         # the augmented grammar; production numbers index into it
    state_count: int
    action: dict[tuple[int, str], list[Action]] = field(default_factory=dict)
    goto: dict[tuple[int, str], int] = field(default_factory=dict)

    @property
    def terminals(self) -> list[str]:
        return list(self.grammar.terminals) + [END_MARKER]

    @property
    def nonterminals(self) -> list[str]:
        return [n for n in self.grammar.nonterminals if n != self.grammar.start]

    def add_action(self, state: int, symbol: str, action: Action) -> None:
        cell = self.action.setdefault((state, symbol), [])
        if action not in cell:
            cell.append(action)

    def conflicts(self) -> list[Conflict]:
        found = []
        for state in range(self.state_count):
            for symbol in self.terminals:
                actions = self.action.get((state, symbol), [])
                if len(actions) > 1:
                    found.append(Conflict(state, symbol, list(actions)))
        return found


def add_shifts_and_gotos(table: LRTable, transitions: dict[tuple[int, str], int]) -> None:
    """Transitions on terminals become shifts; on nonterminals, GOTO entries."""
    for (state, symbol), target in sorted(transitions.items()):
        if table.grammar.is_nonterminal(symbol):
            table.goto[(state, symbol)] = target
        else:
            table.add_action(state, symbol, Action("shift", target))
