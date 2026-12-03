"""Input buffering for the scanner: the two-buffer scheme with sentinels.

PDF phase: Phase 2 (lexical analysis: input buffering).
Concept: "buffer pairs" and "sentinels" (Dragon Book 3.2.1 and 3.2.2, figures 3.3-3.5).

The buffer is one array of 2N+2 slots: two halves of N characters, each followed by a
sentinel slot (None). `lexeme_begin` marks the start of the current lexeme and `forward`
scans ahead. Reading a character needs one test in the common case: is it the sentinel?
Only then do we ask why: at the end of the first half we load the second half, at the end
of the second half we load the first half and wrap around, and anywhere else the sentinel
means the input is finished. `retract()` moves `forward` back one character, also across
the boundary between the halves.
"""

from typing import TextIO

# What next_char() returns at the end of the input.
EOF = ""

DEFAULT_HALF_SIZE = 4096


class TwoBufferInput:
    """Reads a text stream N characters at a time into two alternating buffer halves.

    Layout of `buffer` for N = 4 (S = sentinel slot):
        index:  0 1 2 3 4   5 6 7 8 9
                [first ] S  [second] S

    One deliberate difference from the textbook: the characters of the current lexeme are
    also recorded as they are read. The textbook takes the lexeme from the buffer between
    `lexeme_begin` and `forward`, which fails for lexemes longer than N characters (the
    half holding their start is reloaded). Recording them lets a long string literal span
    any number of reloads, and it remembers the line and column of each character so
    `retract()` can restore the position even across a newline.
    """

    def __init__(self, stream: TextIO, half_size: int = DEFAULT_HALF_SIZE) -> None:
        if half_size < 2:
            # The scanner retracts up to two characters (for "5.x"), so a half must hold two.
            raise ValueError("half_size must be at least 2")
        self._stream = stream
        self._n = half_size
        self.buffer: list[str | None] = [None] * (2 * half_size + 2)
        self.forward = 0        # index of the next character to read
        self.lexeme_begin = 0   # index where the current lexeme started
        self.loads = 0          # how many halves have been loaded (for tests and the report)
        self._loaded_count = 0  # characters read from the stream so far
        self._abs_forward = 0   # position of `forward` counted from the start of the input
        self._line = 1          # line and column of the next character to read
        self._col = 1
        self._eof_reads = 0     # EOF results handed out since the lexeme began
        self._lexeme: list[tuple[str, int, int]] = []  # (char, line, col) read so far
        self._lexeme_start = (1, 1)
        self._load_half(0)

    # --- buffer halves -------------------------------------------------------------

    def _half_start(self, half: int) -> int:
        if half == 0:
            return 0
        return self._n + 1

    def _load_half(self, half: int) -> None:
        """Fill one half from the stream and put a sentinel right after the last character.
        A short read (fewer than N characters) means the input ends inside this half."""
        start = self._half_start(half)
        text = self._stream.read(self._n)
        for offset, char in enumerate(text):
            self.buffer[start + offset] = char
        self.buffer[start + len(text)] = None
        self._loaded_count += len(text)
        self.loads += 1

    def _enter_half(self, half: int) -> None:
        """Move `forward` to the start of `half`, loading it unless it already holds the
        characters that come next (which happens after a retract across the boundary)."""
        if self._abs_forward == self._loaded_count:
            self._load_half(half)
        self.forward = self._half_start(half)

    # --- the scanner's interface ---------------------------------------------------

    def start_lexeme(self) -> None:
        """Begin a new lexeme at the current position (lexemeBegin = forward)."""
        self.lexeme_begin = self.forward
        self._lexeme = []
        self._eof_reads = 0
        self._lexeme_start = (self._line, self._col)

    def next_char(self) -> str:
        """Return the character at `forward` and advance (EOF at the end of input).

        This is the loop of Dragon Book figure 3.5: only a sentinel needs extra tests.
        """
        while True:
            char = self.buffer[self.forward]
            if char is not None:
                break
            if self.forward == self._n:                # sentinel ending the first half
                self._enter_half(1)
            elif self.forward == 2 * self._n + 1:      # sentinel ending the second half
                self._enter_half(0)
            else:                                      # sentinel inside a half: input is over
                self._eof_reads += 1
                return EOF
        self._lexeme.append((char, self._line, self._col))
        self.forward += 1
        self._abs_forward += 1
        if char == "\n":
            self._line += 1
            self._col = 1
        else:
            self._col += 1
        return char

    def retract(self) -> None:
        """Move `forward` back by one character (undoing the last next_char call)."""
        if self._eof_reads > 0:
            # Reading EOF did not move forward, so undoing it does not either.
            self._eof_reads -= 1
            return
        if not self._lexeme:
            raise RuntimeError("cannot retract past the start of the lexeme")
        _, line, col = self._lexeme.pop()
        self._line = line
        self._col = col
        self._abs_forward -= 1
        self.forward -= 1
        # Stepping back over the start of a half lands on the last slot of the other half
        # (skipping that half's sentinel slot).
        if self.forward == -1:
            self.forward = 2 * self._n
        elif self.forward == self._n:
            self.forward = self._n - 1

    def lexeme(self) -> str:
        """The characters read since start_lexeme() (minus any retracted ones)."""
        return "".join(char for char, _, _ in self._lexeme)

    def lexeme_start(self) -> tuple[int, int]:
        """Line and column where the current lexeme begins."""
        return self._lexeme_start

    def position(self) -> tuple[int, int]:
        """Line and column of the next character to be read."""
        return (self._line, self._col)
