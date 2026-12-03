## Character literals

Regular expression: `` `([^`\\\n]\|\\[nt\\`])` ``

| Class | Characters |
|---|---|
| backtick | the backtick |
| backslash | the backslash \ |
| escape_letter | the letters n and t |
| line_end | newline, or end of input |
| other | any other character |

Start state: 0. A dash means the DFA has no move and stops.

| State | Meaning | backtick | backslash | escape_letter | line_end | other | Result |
|---|---|---|---|---|---|---|---|
| 0 | start | 1 | - | - | - | - |  |
| 1 | after the opening backtick | 7 | 2 | 3 | - | 3 | if stuck: error L103 |
| 2 | after a backslash | 3 | 3 | 3 | - | 8 | if stuck: error L103 |
| 3 | one character read | 4 | 10 | 5 | - | 5 | if stuck: error L103 |
| 4 | closed literal | - | - | - | - | - | accept CHR_LIT |
| 5 | more than one character read | 6 | 10 | 5 | - | 5 | if stuck: error L103 |
| 6 | closed literal with several characters | - | - | - | - | - | error L105 |
| 7 | closed empty literal | - | - | - | - | - | error L104 |
| 8 | after a bad escape | 9 | 8 | 8 | - | 8 | if stuck: error L103 |
| 9 | closed literal with a bad escape | - | - | - | - | - | error L106 |
| 10 | after a backslash, several characters read | 5 | 5 | 5 | - | 5 | if stuck: error L103 |
