"""A seven-segment display with a common anode, driven straight from 8 pins: the chip counts through 0 to F with some points lit."""
from fit import fit
from lanes import *  # noqa: F403

c = Draft()
steps(c, 60000)  # 1 ms
for pin, wire in zip(range(8), (0, 1, 2, 4, 5, 6, 8, 9)):
    c.pin(pin, out=WIRE[wire], oe=1)
c = fit(c)
SEGMENTS = dict(zip("0123456789ABCDEF", "abcdef bc abdeg abcdg bcfg acdfg acdefg abc abcdefg abcdfg abcefg cdefg adef bcdeg adefg aefg".split()))
SHOW = ["0", "1", "2.", "3", "4", "5", "6", "7.", "8", "9", "A", "B", "C", "D", "E", "F", "0."]


def item(text):
    b = [s not in SEGMENTS[text[0]] + "p" * (len(text) - 1) for s in "abcdefgp"]
    return [b[0], b[1], b[2], 0, b[3], b[4], b[5], 0, b[6], b[7], 0, 0]


BENCH, FILES, WIRES = "lanes", script(levels([item(t) for t in SHOW] + [[1] * 12])), 16
RATE = 100_000
DECODE = "seven_segment:" + ":".join(f"{s}={n}" for n, s in enumerate("abcdefg")) + ":dp=7:polarity=common-anode"
WANT = [f"seven_segment-1: {t}\n" for t in SHOW[:-1]] + ["seven_segment-1: 0."]
