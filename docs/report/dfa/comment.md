## Comments

Regular expression: `` --[^\n]* ``

| Class | Characters |
|---|---|
| minus | the minus sign - |
| line_end | newline, or end of input |
| other | any other character |

Start state: 0. A dash means the DFA has no move and stops.

| State | Meaning | minus | line_end | other | Result |
|---|---|---|---|---|---|
| 0 | start | 1 | - | - |  |
| 1 | one minus | 2 | - | - |  |
| 2 | inside the comment | 2 | - | 2 | accept COMMENT |
