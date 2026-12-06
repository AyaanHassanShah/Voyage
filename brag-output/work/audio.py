"""Soundtrack for the Voyage brag video: 64 s, 96 BPM, D minor, 48 kHz stereo WAV.

Everything sits on one beat grid counted from 0 s (beat = 0.625 s): a soft electric-piano
pad (Dm - Bb - F - C, one chord per 4 beats), a sub bass on beats 1 and 3, a muted kick
on every beat from bar 2, quiet hats in the pipeline section, swells into the cuts, and
soft plucks (D/A, in key) where the pipeline cards and the run output appear.
"""

import math
import random
import struct
import wave

RATE = 48000
DURATION = 64.0
BEAT = 60 / 96
N = int(RATE * DURATION)
random.seed(7)


def freq(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


left = [0.0] * N
right = [0.0] * N


def add(start: float, length: float, voice, gain: float, pan: float = 0.0) -> None:
    """Mix voice(t_since_start) into the buffers from `start` for `length` seconds."""
    first = int(start * RATE)
    count = min(int(length * RATE), N - first)
    lg, rg = gain * (1 - pan) / 2 * 2 ** 0.5, gain * (1 + pan) / 2 * 2 ** 0.5
    for k in range(max(0, count)):
        value = voice(k / RATE)
        left[first + k] += value * lg
        right[first + k] += value * rg


def envelope(t: float, attack: float, length: float, release: float) -> float:
    if t < attack:
        return t / attack
    if t > length - release:
        return max(0.0, (length - t) / release)
    return 1.0


# --- pad: Dm, Bb, F, C (one chord per bar of 4 beats), electric-piano colour ---
CHORDS = [[62, 65, 69], [58, 62, 65], [60, 65, 69], [60, 64, 67]]   # D F A, Bb D F, C F A, C E G
bar = BEAT * 4
for index in range(int(DURATION / bar) + 1):
    start = index * bar
    notes = CHORDS[index % 4]
    for n, midi in enumerate(notes):
        f = freq(midi)

        def pad(t, f=f):
            env = envelope(t, 0.35, bar + 0.4, 0.6)
            tone = math.sin(2 * math.pi * f * t) + 0.35 * math.sin(2 * math.pi * 2 * f * t) * math.exp(-t * 3)
            tone += 0.25 * math.sin(2 * math.pi * f * 1.003 * t)
            return env * tone
        add(start, bar + 0.4, pad, 0.045, pan=(n - 1) * 0.35)
    # Electric-piano hits on beats 1 and 3 of the bar (bright attack, quick decay).
    for hit in (0, 2):
        for midi in notes:
            f = freq(midi + 12)
            add(start + hit * BEAT, 1.2,
                lambda t, f=f: math.exp(-t * 4.5) * (math.sin(2 * math.pi * f * t) + 0.3 * math.sin(2 * math.pi * 3 * f * t) * math.exp(-t * 9)),
                0.028)
    # Sub bass on the root, beats 1 and 3.
    root = freq(notes[0] - 24 if notes[0] >= 60 else notes[0] - 12)
    for hit in (0, 2):
        add(start + hit * BEAT, BEAT * 1.8,
            lambda t, f=root: envelope(t, 0.01, BEAT * 1.8, 0.25) * math.sin(2 * math.pi * f * t), 0.10)

# --- muted kick on every beat from bar 2 to the last bar; quiet hats on off-beats 7.5-21.25 ---
beats = int(DURATION / BEAT)
for b in range(4, beats - 2):
    t0 = b * BEAT

    def kick(t):
        f = 45 + 55 * math.exp(-t * 30)
        return math.exp(-t * 14) * math.sin(2 * math.pi * f * t)
    add(t0, 0.3, kick, 0.20)
    if 12 <= b < 95:   # 7.5 s to 59.375 s (the close)
        def hat(t):
            return math.exp(-t * 60) * (random.random() * 2 - 1)
        add(t0 + BEAT / 2, 0.08, hat, 0.018, pan=0.4)

# --- swells into the reveal (3.75 s) and the close (21.25 s): airy D and A ---
for cut in (3.75, 59.375):
    for midi in (86, 93):
        f = freq(midi)
        add(cut - 1.25, 1.6,
            lambda t, f=f: (min(t / 1.25, 1.0) ** 2) * math.exp(-max(0.0, t - 1.25) * 6) * math.sin(2 * math.pi * f * t),
            0.02)

# --- plucks: the pipeline cards, each tour stop, the run output, the close ---
# Tour stops start every 7 beats from 15 s; the run prints at 55.625 s; the title at 60 s.
PLUCKS = ([8.125 + k * BEAT for k in range(7)] + [15 + k * 7 * BEAT for k in range(9)]
          + [54.375 + 2 * BEAT, 59.375 + BEAT])
for n, t0 in enumerate(PLUCKS):
    f = freq(74 if n % 2 == 0 else 81)   # D5 / A5
    add(t0, 0.9, lambda t, f=f: math.exp(-t * 7) * math.sin(2 * math.pi * f * t) * (1 + 0.2 * math.sin(2 * math.pi * 2 * f * t)),
        0.05, pan=-0.3 + 0.1 * n)

# --- fade out the last bar, normalize to -3 dBFS, write 16-bit stereo ---
fade = int(1.2 * RATE)
for k in range(fade):
    g = 1 - k / fade
    left[N - fade + k] *= g
    right[N - fade + k] *= g
peak = max(max(abs(v) for v in left), max(abs(v) for v in right))
scale = 0.707 / peak
with wave.open("music.wav", "wb") as out:
    out.setnchannels(2)
    out.setsampwidth(2)
    out.setframerate(RATE)
    frames = bytearray()
    for a, b in zip(left, right):
        frames += struct.pack("<hh", int(a * scale * 32767), int(b * scale * 32767))
    out.writeframes(bytes(frames))
print(f"music.wav: {DURATION} s, peak scaled by {scale:.3f}")
