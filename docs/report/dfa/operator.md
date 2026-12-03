## Operators and separators

Regular expression: `` \+=? \| -=? \| \*=? \| /=? \| %=? \| ==? \| <=? \| >=? \| != \| \. \| , \| \( \| \) \| \[ \| \] ``

| Class | Characters |
|---|---|
| plus | the character + |
| minus | the character - |
| star | the character * |
| slash | the character / |
| percent | the character % |
| equals | the character = |
| less | the character < |
| greater | the character > |
| bang | the character ! |
| dot | the character . |
| comma | the character , |
| lparen | the character ( |
| rparen | the character ) |
| lbracket | the character [ |
| rbracket | the character ] |
| other | any other character, or end of input |

Start state: 0. A dash means the DFA has no move and stops.

| State | Meaning | plus | minus | star | slash | percent | equals | less | greater | bang | dot | comma | lparen | rparen | lbracket | rbracket | other | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | start | 1 | 3 | 5 | 7 | 9 | 11 | 13 | 15 | 17 | 19 | 20 | 21 | 22 | 23 | 24 | - |  |
| 1 | read + | - | - | - | - | - | 2 | - | - | - | - | - | - | - | - | - | - | accept PLUS |
| 2 | read += | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept PLUSEQ |
| 3 | read - | - | - | - | - | - | 4 | - | - | - | - | - | - | - | - | - | - | accept MINUS |
| 4 | read -= | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept MINUSEQ |
| 5 | read * | - | - | - | - | - | 6 | - | - | - | - | - | - | - | - | - | - | accept STAR |
| 6 | read *= | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept STAREQ |
| 7 | read / | - | - | - | - | - | 8 | - | - | - | - | - | - | - | - | - | - | accept SLASH |
| 8 | read /= | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept SLASHEQ |
| 9 | read % | - | - | - | - | - | 10 | - | - | - | - | - | - | - | - | - | - | accept PERCENT |
| 10 | read %= | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept PERCENTEQ |
| 11 | read = | - | - | - | - | - | 12 | - | - | - | - | - | - | - | - | - | - | accept ASSIGN |
| 12 | read == | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept EQ |
| 13 | read < | - | - | - | - | - | 14 | - | - | - | - | - | - | - | - | - | - | accept LT |
| 14 | read <= | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept LE |
| 15 | read > | - | - | - | - | - | 16 | - | - | - | - | - | - | - | - | - | - | accept GT |
| 16 | read >= | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept GE |
| 17 | read ! | - | - | - | - | - | 18 | - | - | - | - | - | - | - | - | - | - | if stuck: error L101 |
| 18 | read != | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept NE |
| 19 | read . | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept DOT |
| 20 | read , | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept COMMA |
| 21 | read ( | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept LPAREN |
| 22 | read ) | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept RPAREN |
| 23 | read [ | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept LBRACKET |
| 24 | read ] | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | accept RBRACKET |
