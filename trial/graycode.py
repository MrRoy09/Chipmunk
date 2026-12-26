"""Gray code: the chip is a position encoder with 8 wires, and turns 40 steps forward and 10 back, one every 100 us."""
from fit import fit
from lanes import *  # noqa: F403

c = Draft()
steps(c, 6000)
PINS = [0, 1, 2, 3, 4, 5, 6, 7]
for pin, wire in zip(PINS, (0, 1, 2, 4, 5, 6, 8, 9)):
    c.pin(pin, out=WIRE[wire], oe=1)
c = fit(c)
PLACE = [250 + n & 255 for n in [*range(40), *range(38, 28, -1)]]


def item(n):
    g = n ^ n >> 1
    b = [g >> k & 1 for k in range(8)]
    return [b[0], b[1], b[2], 0, b[3], b[4], b[5], 0, b[6], b[7], 0, 0]


BENCH, FILES, WIRES = "lanes", script(levels([item(n) for n in PLACE])), 16
RATE = 1_000_000
DECODE, MORE = "graycode:" + ":".join(f"d{n}={n}" for n in range(8)), ["-A", "graycode=phase:increment"]
phases = [f"graycode-1: {a}\n" for a in PLACE]
WANT = phases[:40] + ["graycode-1: +1"] + phases[40:-1]  # it gives the direction once, when that changes
