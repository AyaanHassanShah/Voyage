## Identifiers and keywords

Regular expression: `` [A-Za-z_][A-Za-z0-9_]* ``

| Class | Characters |
|---|---|
| letter | A-Z and a-z |
| digit | 0-9 |
| underscore | the underscore _ |
| other | any other character, or end of input |

Start state: 0. A dash means the DFA has no move and stops.

| State | Meaning | letter | digit | underscore | other | Result |
|---|---|---|---|---|---|---|
| 0 | start | 1 | - | 1 | - |  |
| 1 | inside a name | 1 | 1 | 1 | - | accept ID |
