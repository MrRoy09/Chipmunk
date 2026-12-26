"""TDM audio, 8 channels of 16 bits at 8 kHz (a 1.024 MHz bit clock, 0.1% off): the chip sends three frames, each begun by a pulse of one bit."""
import waves
from fit import fit
from lanes import *  # noqa: F403

c = Draft()
serial(c, 29, rest=(0,) * 6, lanes=3)
drive(c, {0: 0, 1: 1, 3: 2})
c = fit(c)
FRAMES = [[0x1111 * n + f & 0xFFFF for n in range(1, 9)] for f in (0, 0x0A05, 0x8000)]
bits = [(0, 0)] * 3
for f in FRAMES:
    data = [int(b) for v in f for b in f"{v:016b}"]
    bits[-1] = (1, bits[-1][1])  # the pulse comes with the bit before the first one
    bits += [(0, b) for b in data]
bits += [(0, 0)] * 5
wires = [[v for _ in bits for v in (0, 1)], [f for f, d in bits for _ in "ab"], [d for f, d in bits for _ in "ab"]]
BENCH, FILES, WIRES, FLAGS = "lanes", script([waves.pack(w, 0) for w in wires]), 16, ["+lanes=3", "+low=ff"]
RATE = 20_000_000
DECODE = "tdm_audio:clock=0:frame=1:data=3:bps=16:channels=8"
WANT = [f"Channel {n + 1}: {v:04x}" for f in FRAMES for n, v in enumerate(f)]
