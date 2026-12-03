## String literals

Regular expression: `` '([^'\\\n]\|\\[nt\\'])*' ``

| Class | Characters |
|---|---|
| quote | the single quote ' |
| backslash | the backslash \ |
| escape_letter | the letters n and t |
| line_end | newline, or end of input |
| other | any other character |

Start state: 0. A dash means the DFA has no move and stops.

| State | Meaning | quote | backslash | escape_letter | line_end | other | Result |
|---|---|---|---|---|---|---|---|
| 0 | start | 1 | - | - | - | - |  |
| 1 | inside the string | 3 | 2 | 1 | - | 1 | if stuck: error L102 |
| 2 | after a backslash | 1 | 1 | 1 | - | 4 | if stuck: error L102 |
| 3 | closed string | - | - | - | - | - | accept STR_LIT |
| 4 | inside, after a bad escape | 6 | 5 | 4 | - | 4 | if stuck: error L102 |
| 5 | after a backslash, after a bad escape | 4 | 4 | 4 | - | 4 | if stuck: error L102 |
| 6 | closed string with a bad escape | - | - | - | - | - | error L106 |
