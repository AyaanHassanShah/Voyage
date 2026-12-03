## Integer and real numbers

Regular expression: `` [0-9]+ (int)  \|  [0-9]+\.[0-9]+ (real) ``

| Class | Characters |
|---|---|
| digit | 0-9 |
| dot | the period . |
| letter | A-Z, a-z and _ |
| other | any other character, or end of input |

Start state: 0. A dash means the DFA has no move and stops.

| State | Meaning | digit | dot | letter | other | Result |
|---|---|---|---|---|---|---|
| 0 | start | 1 | - | - | - |  |
| 1 | digits (an int) | 1 | 2 | 4 | - | accept INT_LIT |
| 2 | digits and a dot | 3 | - | - | - |  |
| 3 | digits, dot, digits (a real) | 3 | - | 4 | - | accept REAL_LIT |
| 4 | a number running into letters | 4 | - | 4 | - | error L107 |
