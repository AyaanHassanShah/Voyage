# 1. Language specification and grammar design (PDF Phase 1)

This chapter defines the Voyage language, its operators and their precedence, the
grammar (BNF, generated from the parser), the ambiguities a careless design would have
had and how Voyage avoids them, the Chomsky classification of the language, and the
architecture of the compiler. The full specification is `docs/SPEC.md`.

## 1.1 Overview

Voyage is a small, statically typed, imperative language with a space-travel theme.
Design goals: one-key typing (`.` ends a statement, no shift-heavy braces), meaningful
keywords, and a language that is fun to write. Files use the extension `.voy` and are
compiled and run with `voy prog.voy`.

A program is a list of global declarations and missions (functions) in any order,
followed by exactly one nameless `launch ... halt` block, the entry point.

```
mission int square(int n)
  land n * n.
end

launch
  int x.
  listen x.
  beam 'square is', square(x).
halt
```

## 1.2 Lexical elements

| Item | Rule |
|---|---|
| Statement terminator | `.` |
| Identifiers | A letter or `_`, then letters, digits or `_`. Case-sensitive; camelCase by convention |
| Integer literal | One or more digits: `42` |
| Real literal | Digits, a dot, digits: `3.14`. `5.` is the int `5` followed by a terminator; `.5` is not a literal |
| String literal | Single quotes: `'hello'` |
| Character literal | Backticks around exactly one character or escape: `` `a` `` |
| Escapes | `\n`, `\t`, `\\`, `\'` in strings; `` \` `` in characters |
| Booleans | `on`, `off` |
| Comments | `--` to the end of the line (so `5--3` is `5` and a comment; write `5 - -3`) |
| Separators | `,` `(` `)` `[` `]` |
| Block close | `end` for every block, except `launch`, which closes with `halt` |
| Whitespace | Spaces, tabs and newlines are ignored outside literals |

### Keywords (35, lowercase, reserved)

| Group | Keywords |
|---|---|
| Program structure | `launch` `halt` `mission` `land` |
| Conditionals | `if` `then` `elif` `else` `end` |
| Loops | `orbit` `from` `to` `by` `while` `again` `times` `eject` `skip` |
| Switch | `aim` `hit` `miss` |
| Input/output | `beam` `listen` |
| Logical and range | `and` `or` `not` `in` |
| Literals | `on` `off` |
| Types | `int` `real` `chr` `str` `bit` |
| Other | `swap` |

`size` is not a keyword: it is a predefined mission in the global scope, so declaring a
name `size` is an error.

## 1.3 Data types

| Type | Meaning | Default value |
|---|---|---|
| `int` | Integer | `0` |
| `real` | Floating point | `0.0` |
| `chr` | Character | the null character |
| `str` | String | `''` |
| `bit` | Boolean | `off` |
| arrays | Fixed-size array of one scalar type, zero-based, bounds-checked | every slot gets its type's default |

The only implicit conversion is widening `int` to `real`. Every other conversion is an
explicit cast written like a call to the type name:

| Cast | Allowed from | Result |
|---|---|---|
| `int(x)` | `real`, `chr`, `bit` | truncates a real toward zero; a character's code; `on` is 1, `off` is 0 |
| `real(x)` | `int` | the same value as a real |
| `chr(x)` | `int` | the character with that code (run-time error if out of range) |
| `str(x)` | any scalar | the value as text, as `beam` prints it |
| `bit(x)` | `int` | `off` if 0, otherwise `on` |

Scalar types use name equivalence; array types use structural equivalence on the
element type only (`int a[3]` and `int b[5]` are both "array of int").

## 1.4 Statements and constructs

| PDF construct | Voyage syntax |
|---|---|
| Declaration, initialization | `int x.`  `int x = 5.` |
| Assignment | `x = 7.`  `x += 1.` (also `-= *= /= %=`; `+=` on `str` concatenates) |
| Arrays | `int a[5].`  `int a[3] = [1, 2, 3].`  `int a[] = [7, 8, 9].`  `a[i]`  `size(a)` |
| IF, IF-ELSE, nested IF | `if c then ... end`  `if c then ... else ... end` (each `if` has its own `end`) |
| Chained conditions | `if c1 then ... elif c2 then ... else ... end` |
| SWITCH-CASE, DEFAULT | `aim x hit 1, 2 ... hit 3 ... miss ... end` (`miss` is the default, no fallthrough) |
| FOR | `orbit i from a to b by k ... end` (`k` a nonzero int literal, default 1) |
| WHILE | `orbit while c ... end` |
| DO-WHILE | `orbit ... again while c.` |
| Count loop | `orbit n times ... end` |
| Break, continue | `eject.`  `skip.` |
| Swap | `swap a, b.` |
| Functions | `mission int f(int a, real b) ... land e. end`; no result: `mission g(str s) ... end` with bare `land.` |
| Calls | `f(1, 2.5)` in an expression; `g('crew').` as a statement |
| Input, output | `listen x.`  `beam 'sum is', a + b.` |

## 1.5 Operators, precedence and associativity

| Group | Operators |
|---|---|
| Arithmetic | `+ - * / %` (`+` also concatenates strings) |
| Relational | `> < >= <=` |
| Equality | `== !=` |
| Logical | `and or not` |
| Assignment (statements only) | `= += -= *= /= %=` |
| Range test | `x in 18 to 60` (both ends inclusive) |
| Cast | `int(x) real(x) chr(x) str(x) bit(x)` |

| Level (highest first) | Operators | Associativity |
|---|---|---|
| 1 | indexing `a[i]`, calls `f(x)`, casts `real(x)`, parentheses | left |
| 2 | unary `-` | right |
| 3 | `* / %` | left |
| 4 | `+ -` | left |
| 5 | `< > <= >=` and `x in a to b` | non-associative |
| 6 | `== !=` | non-associative |
| 7 | `not` | right |
| 8 | `and` | left |
| 9 | `or` | left |

How the grammar encodes the table: there is one nonterminal per level (a *stratified*
expression grammar), so the parser needs no precedence declarations.

- A higher level is a lower nonterminal in the grammar, so it is reduced first and binds
  tighter: `a + b * c` is `a + (b * c)`.
- Left associativity is a left-recursive production (`add_expr : add_expr + mul_expr`),
  right associativity a right-recursive one (`unary : - unary`).
- Non-associativity is a production whose operands both come from the level *below*
  (`rel_expr : add_expr < add_expr`), so `a < b < c` and `a == b == c` are syntax errors.
- `not a == b` means `not (a == b)` because `not` (level 7) is looser than `==` (level 6).
- Assignment is a statement, not an expression, so `x = y = 3.` is a syntax error.

## 1.6 Grammar (BNF)

The BNF below is generated from the productions of the PLY parser (`python voy.py --bnf`),
so the report and the real parser can never disagree.

<!-- BNF:BEGIN (generated by `python voy.py --bnf` from Stage 2 on; do not edit by hand) -->
```
; Voyage grammar in BNF.
; Generated from the PLY parser by `python voy.py --bnf`; do not edit by hand.
; <name> is a nonterminal, 'text' a keyword or operator, ID/INT_LIT/... a token class.
; <empty> derives the empty string.
; Productions with `error` are PLY's error-recovery rules (resynchronize at '.' or 'end').
; <comparison_chain> and <equality_chain> are error productions: they recognize
; a < b < c and a == b == c only to report error P203 (these operators do not chain).

<expr>             ::= <or_expr>

<or_expr>          ::= <or_expr> 'or' <and_expr>
                     | <and_expr>

<and_expr>         ::= <and_expr> 'and' <not_expr>
                     | <not_expr>

<program>          ::= <top_items>

<not_expr>         ::= 'not' <not_expr>
                     | <eq_expr>

<top_items>        ::= <top_items> <top_item>
                     | <empty>

<top_item>         ::= <declaration>
                     | <mission>
                     | <launch_block>
                     | error '.'
                     | error 'end'

<eq_expr>          ::= <rel_expr> <eq_op> <rel_expr>
                     | <rel_expr>
                     | <equality_chain>

<launch_block>     ::= 'launch' <stmts> 'halt'

<equality_chain>   ::= <rel_expr> <eq_op> <rel_expr> <eq_op> <rel_expr>
                     | <equality_chain> <eq_op> <rel_expr>

<mission>          ::= 'mission' <type_name> ID '(' <params> ')' <stmts> 'end'
                     | 'mission' ID '(' <params> ')' <stmts> 'end'

<eq_op>            ::= '=='
                     | '!='

<params>           ::= <param_list>
                     | <empty>

<param_list>       ::= <param>
                     | <param_list> ',' <param>

<rel_expr>         ::= <add_expr> <rel_op> <add_expr>
                     | <add_expr> 'in' <add_expr> 'to' <add_expr>
                     | <add_expr>
                     | <comparison_chain>

<param>            ::= <type_name> ID
                     | <type_name> ID '[' ']'

<comparison_chain> ::= <add_expr> <rel_op> <add_expr> <rel_op> <add_expr>
                     | <comparison_chain> <rel_op> <add_expr>

<declaration>      ::= <type_name> ID '.'
                     | <type_name> ID '=' <initializer> '.'
                     | <type_name> ID '[' <array_size> ']' '.'
                     | <type_name> ID '[' <array_size> ']' '=' <initializer> '.'

<rel_op>           ::= '<'
                     | '>'
                     | '<='
                     | '>='

<array_size>       ::= <expr>
                     | <empty>

<add_expr>         ::= <add_expr> '+' <mul_expr>
                     | <add_expr> '-' <mul_expr>
                     | <mul_expr>

<initializer>      ::= <expr>
                     | <array_literal>

<array_literal>    ::= '[' ']'
                     | '[' <expr_list> ']'

<mul_expr>         ::= <mul_expr> '*' <unary_expr>
                     | <mul_expr> '/' <unary_expr>
                     | <mul_expr> '%' <unary_expr>
                     | <unary_expr>

<stmts>            ::= <stmts> <stmt>
                     | <empty>

<unary_expr>       ::= '-' <unary_expr>
                     | <primary>

<stmt>             ::= <declaration>
                     | <assign_stmt>
                     | <if_stmt>
                     | <orbit_stmt>
                     | <aim_stmt>
                     | <eject_stmt>
                     | <skip_stmt>
                     | <swap_stmt>
                     | <beam_stmt>
                     | <listen_stmt>
                     | <land_stmt>
                     | <call_stmt>
                     | error '.'
                     | error 'end'

<primary>          ::= INT_LIT
                     | REAL_LIT
                     | STR_LIT
                     | CHR_LIT
                     | 'on'
                     | 'off'
                     | <ref>
                     | <call>
                     | <type_name> '(' <expr> ')'
                     | '(' <expr> ')'

<assign_stmt>      ::= <ref> <assign_op> <expr> '.'

<assign_op>        ::= '='
                     | '+='
                     | '-='
                     | '*='
                     | '/='
                     | '%='

<eject_stmt>       ::= 'eject' '.'

<ref>              ::= ID
                     | ID '[' <expr> ']'

<skip_stmt>        ::= 'skip' '.'

<swap_stmt>        ::= 'swap' <expr> ',' <expr> '.'

<call>             ::= ID '(' <args> ')'

<beam_stmt>        ::= 'beam' <expr_list> '.'
                     | 'beam' '.'

<args>             ::= <expr_list>
                     | <empty>

<expr_list>        ::= <expr>
                     | <expr_list> ',' <expr>

<listen_stmt>      ::= 'listen' <ref> '.'

<land_stmt>        ::= 'land' <expr> '.'
                     | 'land' '.'

<type_name>        ::= 'int'
                     | 'real'
                     | 'chr'
                     | 'str'
                     | 'bit'

<call_stmt>        ::= <call> '.'

<empty>            ::= ε

<if_stmt>          ::= 'if' <expr> 'then' <stmts> <elif_list> <else_part> 'end'

<elif_list>        ::= <elif_list> 'elif' <expr> 'then' <stmts>
                     | <empty>

<else_part>        ::= 'else' <stmts>
                     | <empty>

<orbit_stmt>       ::= 'orbit' 'while' <expr> <stmts> 'end'
                     | 'orbit' ID 'from' <add_expr> 'to' <add_expr> <step> <stmts> 'end'
                     | 'orbit' <expr> 'times' <stmts> 'end'
                     | 'orbit' <do_body> 'again' 'while' <expr> '.'
                     | 'orbit' 'again' 'while' <expr> '.'

<step>             ::= 'by' <add_expr>
                     | <empty>

<do_body>          ::= <stmt>
                     | <do_body> <stmt>

<aim_stmt>         ::= 'aim' <expr> <arms> 'end'

<arms>             ::= <arm>
                     | <arms> <arm>

<arm>              ::= 'hit' <expr_list> <stmts>
                     | 'miss' <stmts>
```
<!-- BNF:END -->

## 1.7 Ambiguities and how Voyage resolves them

Voyage's grammar is unambiguous by design. Three ambiguities that a careless design would
have had are discussed here.

### Dangling else

The classic C-style grammar is ambiguous:

```
S -> if E then S | if E then S else S | other
```

The sentence `if a then if b then x else y` has two parse trees: the `else` can belong to
the inner `if` or to the outer one.

```
  tree 1: else belongs to the inner if      tree 2: else belongs to the outer if

  S                                         S
  |- if a then                              |- if a then
  |- S                                      |- S
     |- if b then                           |  |- if b then
     |- S: x                                |  |- S: x
     |- else                                |- else
     |- S: y                                |- S: y
```

In Voyage every `if` is closed by its own `end`, so the two meanings must be written
differently, and each text has exactly one tree:

```
if a then if b then x. else y. end end   -- else belongs to the inner if
if a then if b then x. end else y. end   -- else belongs to the outer if
```

### Chained `else if`

If `else if` could share one `end`, then `if a then ... else if b then ... end` would be
both a complete chain and an unfinished nested `if` still waiting for a second `end`.
Inside an outer block that also ends with `end`, the parser could not tell which `end`
closes what: the dangling-else problem again. Voyage uses a separate keyword `elif`, so a
chain and a nested `if` start with different tokens and one `end` closes the whole chain.

### The v1 `to` conflict

In version 1 of the design, `to` meant three things: conversion (`x to real`), range
(`x in 1 to 10`) and loop bound (`from 0 to n`). In `orbit i from i + 1 to n`, the LALR(1)
parser met `to` after `i + 1` and had a shift/reduce conflict: shift `to` as a conversion,
or reduce `i + 1` as the finished lower bound. The precedence declarations resolved it in
favour of the shift (conversion), so the parser then failed on `n`. Version 2 writes casts
as `real(x)`, so `to` has exactly one meaning (it separates two bounds) and the conflict
is gone: PLY reports zero conflicts for the Voyage grammar. This is a concrete example of a
shift/reduce conflict found by reading `parser.out`.

## 1.8 Chomsky classification

| Level | Part of Voyage | Justification |
|---|---|---|
| Type 3 (regular) | Tokens | Every token class is described by a regular expression and recognized by a DFA (chapter 2) |
| Type 2 (context-free) | Syntax | Every BNF production has a single nonterminal on its left side; nested blocks (`if` inside `orbit` inside `if` ... each closed by `end`) need a stack, so the syntax is not regular |
| Type 1 (context-sensitive) | Declare-before-use, type agreement, argument counts | These depend on context elsewhere in the program, which a context-free grammar cannot express, so the semantic phase checks them with the symbol table |

The grammar itself is Type 2 and, more specifically, LALR(1): PLY builds its parsing
table with no shift/reduce and no reduce/reduce conflicts.

## 1.9 Compiler architecture

```
                         source program (prog.voy)
                                   |
                                   v
  +-----------------------------------------------------------+
  | Scanner        two-buffer input, DFAs, keyword table      |  Phase 2   voyage/lexer
  +-----------------------------------------------------------+
                                   |  tokens
                                   v
  +-----------------------------------------------------------+
  | Parser         PLY LALR(1) tables, error recovery         |  Phase 3   voyage/parser
  +-----------------------------------------------------------+
                                   |  abstract syntax tree
                                   v
  +-----------------------------------------------------------+       +------------------+
  | Semantic checker  scopes, types, casts, overloading       |  P4   |  Symbol table    |
  +-----------------------------------------------------------+ <---> |  (scope stack)   |
                                   |  annotated AST                   +------------------+
                                   v                                   shared by checker,
  +-----------------------------------------------------------+       TAC generator and
  | TAC generator  quadruples, jumping code, labels           |  P5   code generator
  +-----------------------------------------------------------+
                                   |  three-address code
                                   v
  +-----------------------------------------------------------+       +------------------+
  | Optimizer      blocks, CFG, data flow, local and global   |  P6   |  Diagnostics     |
  |                passes, loop optimization                  |       |  (error reporter)|
  +-----------------------------------------------------------+       +------------------+
                                   |  optimized TAC                    shared by every
                                   v                                   phase and the VM
  +-----------------------------------------------------------+
  | Code generator instruction selection, getReg, DAG codegen,|  P7   voyage/backend
  |                Sethi-Ullman ordering, peephole            |
  +-----------------------------------------------------------+
                                   |  target instructions
                                   v
  +-----------------------------------------------------------+
  | VM             registers, stack frames, I/O, run-time     |       voyage/backend/vm.py
  |                checks                                     |
  +-----------------------------------------------------------+
                                   |
                                   v
                            program output
```

| Component | Input | Output | Role |
|---|---|---|---|
| Scanner (`voyage/lexer`) | characters | tokens | Reads the source through two buffer halves with sentinels; DFAs recognize identifiers, numbers, strings, characters, comments and operators; a keyword table separates keywords from identifiers; lexical errors are reported and skipped. |
| Parser (`voyage/parser`) | tokens | AST | PLY builds an LALR(1) table from the stratified BNF; the semantic actions of the productions build the AST; the `error` token resynchronizes at `.` and `end`. |
| Semantic checker (`voyage/semantic`) | AST | annotated AST, symbol tables | Builds the scopes, gives every expression a type, inserts explicit casts for `int` to `real` widening, resolves overloads, and reports every semantic error. |
| TAC generator (`voyage/ir`) | annotated AST | quadruples | Translates every construct into three-address code with temporaries and labels; conditions become jumping code with short-circuit `and`/`or`. |
| Optimizer (`voyage/opt`) | TAC | optimized TAC | Splits code into basic blocks, builds the CFG, runs data-flow analyses and the passes (folding, propagation, CSE, dead code, loop optimization). |
| Code generator (`voyage/backend`) | optimized TAC | target instructions | Selects instructions by pattern, allocates registers with register and address descriptors and `getReg`, orders expression evaluation by Sethi-Ullman numbers, and cleans up with a peephole pass. |
| VM (`voyage/backend/vm.py`) | target instructions | program output | Executes the instructions with registers, a call stack of activation records, a globals area and run-time checks. |
| Symbol table (`voyage/semantic/symbols.py`) | | | Scope stack used during checking; every closed scope is kept for `--symbols` and later phases. |
| Diagnostics (`voyage/diagnostics.py`) | | | Collects errors from every phase in one format. The driver stops after any phase that reported an error. |
| Driver (`voyage/driver.py`) | | | Runs the phases in order and prints the sections asked for on the command line. |

The scanner, parser and semantic checker form the **front end** (they depend on Voyage,
not on the machine); TAC is the boundary; the code generator and VM form the **back end**
(they depend on the target machine, not on Voyage). The optimizer works on TAC, so it is
independent of both.
