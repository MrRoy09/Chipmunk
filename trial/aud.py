"""AUD, the branch trace port of Hitachi's SH processors: the chip is the processor and reports where it jumped.

Clock (2.5 MHz), sync and four data wires. With sync high a nibble says how many follow, then sync is low and the
address comes, lowest nibble first; only the nibbles that changed are sent.
"""
import waves
from fit import fit
from lanes import *  # noqa: F403

c = Draft()
serial(c, 12)
drive(c, {0: 0, 1: 1, 3: 2, 4: 3, 6: 4, 7: 5})
c = fit(c)
JUMPS = [(0x0C001234, 8), (0x0C005678, 4), (0x0C00569A, 2), (0x0C005690, 1), (0xA0000000, 8)]
cycles = [(1, 3)] * 4
for address, count in JUMPS:
    cycles += [(1, {1: 8, 2: 9, 4: 10, 8: 11}[count])] + [(0, address >> 4 * n & 15) for n in range(count)] + [(1, 3)] * 2
cycles += [(1, 3)] * 3
wires = [[v for _ in cycles for v in (0, 1)], [s for s, d in cycles for _ in "ab"]] + [[d >> k & 1 for s, d in cycles for _ in "ab"] for k in (3, 2, 1, 0)]
BENCH, FILES, WIRES = "lanes", script([waves.pack(w, 1) for w in wires]), 16
RATE = 30_000_000
DECODE = "aud:audck=0:naudsync=1:audata3=3:audata2=4:audata1=6:audata0=7"
WANT = [f"0x{a:08X}" for a, n in JUMPS]
