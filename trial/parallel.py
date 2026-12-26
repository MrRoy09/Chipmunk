"""A parallel bus of 8 data wires and a clock, a word every microsecond: the chip writes, as to a display or a DAC.
The clock rises in the middle of each word."""
from fit import fit
from lanes import *  # noqa: F403

c = Draft()
steps(c, 60)
for pin, wire in zip((0, 1, 3, 4, 5, 6, 7), (0, 1, 4, 5, 6, 8, 9)):
    c.pin(pin, out=WIRE[wire], oe=1)
c.out(0, WIRE[2])
c.pin(2, out="glue10", oe=1)
c = fit(c)
WORDS = [0x55, 0xAA, 0x00, 0xFF, *b"chipmunk", 0x01, 0x80, 0x7E]


def item(v):
    b = [v >> k & 1 for k in range(8)]
    return [b[0], b[1], b[2], 0, b[3], b[4], b[5], 0, b[6], b[7], 0, 0]


BENCH, FILES, WIRES, FLAGS = "lanes", script(levels([item(v) for v in WORDS + [0]])), 16, ["+low=04"]
RATE = 30_000_000
DECODE = "parallel:clk=2:d0=0:d1=1:d2=8:d3=3:d4=4:d5=5:d6=6:d7=7"
WANT = [f"parallel-1: {v:02x}" for v in WORDS]
