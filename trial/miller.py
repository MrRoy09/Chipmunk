"""Miller code as an NFC reader sends it (ISO 14443 A), 106 kbit/s: REQA, then the first anticollision command.

The wave player with cells of a quarter bit; low is a pause in the field. The decoder gives the bits: a 0 to start,
each byte lowest bit first and, for whole bytes, its odd parity, then a 0 to end.
"""
import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, 142, rest=1)  # 105.6 kbit/s
byte = lambda b: [b >> i & 1 for i in range(8)] + [1 ^ b.bit_count() & 1]  # noqa: E731
FRAMES = [[0] + [0x26 >> i & 1 for i in range(7)] + [0], [0] + byte(0x93) + byte(0x20) + [0]]
levels = [1] * 40
for bits in FRAMES:
    before = 0
    for b in bits:
        levels += [1, 1, 0, 1] if b else [1, 1, 1, 1] if before else [0, 1, 1, 1]
        before = b
    levels += [1] * 40
BENCH = "player"
FILES = {"bytes": waves.pack(levels, 1)}
RATE = 6_000_000
DECODE, MORE = "miller:data=0:baudrate=106000", ["-A", "miller=bitstring"]
text = ["".join(map(str, f)) for f in FRAMES]
WANT = [" ".join(t[i:i + 4] for i in range(0, len(t), 4)) for t in text]
