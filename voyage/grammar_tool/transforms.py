"""Grammar transformations for top-down parsing: left-recursion elimination and left
factoring.

PDF phase: Phase 3 (left recursion elimination, left factoring).
Concept: eliminating immediate left recursion, Algorithm 4.19 (eliminating all left
recursion) and Algorithm 4.21 (left factoring) of the Dragon Book (4.3.3, 4.3.4).

Immediate: A -> A a1 | ... | A am | b1 | ... | bn becomes A -> b1 A' | ... | bn A' and
A' -> a1 A' | ... | am A' | eps. General: order the nonterminals A1..An; for each Ai,
first replace every Ai -> Aj g (j < i) by Aj's alternatives followed by g, then remove
Ai's immediate left recursion. Left factoring: while two alternatives of A share a
prefix a, replace them by A -> a A' and give A' the different tails.
Each function returns the new grammar and a log of what changed.
"""

from voyage.grammar_tool.grammar import EPSILON, Grammar, fresh_name, grammar_from_rules

Rules = dict[str, list[tuple[str, ...]]]


def _rules_of(grammar: Grammar) -> tuple[list[str], Rules]:
    order = list(grammar.nonterminals)
    rules = {head: [p.body for p in grammar.alternatives(head)] for head in order}
    return order, rules


def _text(head: str, bodies: list[tuple[str, ...]]) -> str:
    return f"{head} -> " + " | ".join(" ".join(body) if body else EPSILON for body in bodies)


def _taken_names(order: list[str], rules: Rules) -> list[str]:
    names = list(order)
    for bodies in rules.values():
        for body in bodies:
            names.extend(body)
    return names


def is_left_recursive(grammar: Grammar) -> bool:
    """True if some A derives A x in one or more steps (looking at the first symbol of
    each alternative; enough for the demo grammars, which have no nullable prefixes)."""
    starts = {head: set() for head in grammar.nonterminals}
    for production in grammar.productions:
        if production.body and grammar.is_nonterminal(production.body[0]):
            starts[production.head].add(production.body[0])
    for head in grammar.nonterminals:
        seen: set[str] = set()
        pending = list(starts[head])
        while pending:
            symbol = pending.pop()
            if symbol == head:
                return True
            if symbol not in seen:
                seen.add(symbol)
                pending.extend(starts[symbol])
    return False


def _split_immediate(head: str, bodies: list[tuple[str, ...]], prime: str) -> Rules:
    """Remove immediate left recursion from one nonterminal's alternatives."""
    tails = [body[1:] for body in bodies if body and body[0] == head]
    others = [body for body in bodies if not (body and body[0] == head)]
    if not tails:
        return {head: bodies}
    return {
        head: [body + (prime,) for body in others],
        prime: [tail + (prime,) for tail in tails] + [()],
    }


def eliminate_left_recursion(grammar: Grammar) -> tuple[Grammar, list[str]]:
    """Algorithm 4.19. New A' rules are listed right after A."""
    order, rules = _rules_of(grammar)
    final_order: list[str] = []
    log: list[str] = []
    for i, head in enumerate(order):
        for earlier in order[:i]:
            if any(body and body[0] == earlier for body in rules[head]):
                substituted: list[tuple[str, ...]] = []
                for body in rules[head]:
                    if body and body[0] == earlier:
                        substituted.extend(delta + body[1:] for delta in rules[earlier])
                    else:
                        substituted.append(body)
                log.append(f"substitute {earlier} in {head}: {_text(head, substituted)}")
                rules[head] = substituted
        prime = fresh_name(head, _taken_names(order + final_order, rules))
        before = _text(head, rules[head])
        split = _split_immediate(head, rules[head], prime)
        rules.update(split)
        final_order.append(head)
        if prime in split:
            final_order.append(prime)
            log.append(f"{before}  becomes  {_text(head, split[head])} ; "
                       f"{_text(prime, split[prime])}")
    return grammar_from_rules(grammar.name, final_order, rules, grammar.start), log


def _common_prefix(bodies: list[tuple[str, ...]]) -> tuple[str, ...]:
    prefix = bodies[0]
    for body in bodies[1:]:
        length = 0
        while length < min(len(prefix), len(body)) and prefix[length] == body[length]:
            length += 1
        prefix = prefix[:length]
    return prefix


def _factorable_prefix(bodies: list[tuple[str, ...]]) -> tuple[str, ...] | None:
    """The longest prefix shared by two or more alternatives that start with the same
    symbol (first such group in order), or None."""
    first_symbols: list[str] = []
    for body in bodies:
        if body and body[0] not in first_symbols:
            first_symbols.append(body[0])
    for symbol in first_symbols:
        group = [body for body in bodies if body and body[0] == symbol]
        if len(group) >= 2:
            return _common_prefix(group)
    return None


def needs_left_factoring(grammar: Grammar) -> bool:
    return any(_factorable_prefix([p.body for p in grammar.alternatives(head)]) is not None
               for head in grammar.nonterminals)


def left_factor(grammar: Grammar) -> tuple[Grammar, list[str]]:
    """Algorithm 4.21, repeated until no two alternatives share a prefix."""
    order, rules = _rules_of(grammar)
    log: list[str] = []
    changed = True
    while changed:
        changed = False
        for head in list(order):
            prefix = _factorable_prefix(rules[head])
            if prefix is None:
                continue
            prime = fresh_name(head, _taken_names(order, rules))
            before = _text(head, rules[head])
            group = [body for body in rules[head] if body[:len(prefix)] == prefix]
            new_bodies: list[tuple[str, ...]] = []
            for body in rules[head]:
                if body is group[0]:
                    new_bodies.append(prefix + (prime,))   # keeps the group's position
                elif body[:len(prefix)] != prefix:
                    new_bodies.append(body)
            rules[head] = new_bodies
            rules[prime] = [body[len(prefix):] for body in group]
            order.insert(order.index(head) + 1, prime)
            log.append(f"{before}  becomes  {_text(head, rules[head])} ; "
                       f"{_text(prime, rules[prime])}")
            changed = True
            break   # start again: the new rules may need factoring too
    return grammar_from_rules(grammar.name, order, rules, grammar.start), log
