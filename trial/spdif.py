"""S/PDIF out, 48 kHz stereo: the chip makes the code, the preambles and the blocks of 192 frames.

The host only gives the data: 28 bits for each half of a frame (24 of sample, lowest first, then
valid, user, status, parity), packed lowest bit first, 7 bytes a frame, 336,000 bytes a second.
Queue the first bytes, then GO 0. The line is pin0.

A cell (half a bit) is 60 MHz / 6.144 MHz = 9.77 clocks. The chip makes 49 cells of 10 clocks and
15 of 9 in every 64, so the rate is exact, and the edges lie within 1.52 clocks (25 ns, 0.16 cell)
of each other around their places. With a 60 MHz clock it cannot be under 1 clock (0.1 cell). As I
remember the standard, and not checked against its text, a sender may have 0.05 cell and a receiver
must take 0.2: more than a sender is allowed, less than a receiver must take.
The line changes at the start of every bit, and in the middle of a 1. The preambles break that rule, so an
FSM plays them, a row for each cell: a row says whether the line changes at its end.
"""
from fit import Draft, fit

B, M, W = [0, 0, 1, 1, 1, 0, 0, 1], [0, 0, 1, 0, 0, 1, 1, 1], [0, 0, 1, 0, 1, 1, 0, 1]  # change at the end of each cell?

c = Draft()
# The cell: 10 clocks; every 4th is 9, but not every 64th.
c.cnt(0, period=9, start_value=3, start="glue1", en=1)
c.cnt(1, period=3, en="cnt0")                                             # every 4th cell
c.glue(0, lambda t: t, "cnt1")
c.cnt(2, period=15, en="glue0")                                           # every 64th
c.glue(1, lambda fourth, not_this: fourth & (1 ^ not_this), "glue0", "cnt2")  # skip a clock
# FSM outputs: 0 the line changes at the end of this cell, 1 data, 2 before the start
rows = {"idle": ("go0", "arm", 0b100), "arm": ("cnt0", "b0", 0b101)}
for name, changes, after in (("b", B, "left"), ("m", M, "left"), ("w", W, "right")):
    for i, change in enumerate(changes):
        rows[f"{name}{i}"] = ("cnt0", f"{name}{i + 1}" if i < 7 else after, change)
rows["left"] = ("cnt4", "w0", 0b010)
rows["right"] = ("cnt4", "cnt5", "b0", "m0", 0b010)
c.fsm(0, ["go0", "cnt0", "cnt4", "cnt5"], rows)
c.glue(2, lambda y, tick, hold: (y ^ tick) & (1 ^ hold), "glue2", "cnt0", "fsm0.2")          # second half of a bit
c.glue(3, lambda data, change, half, bit: half | bit if data else change, "fsm0.1", "fsm0.0", "glue2", "shr0")
c.glue(4, lambda y, tick, change: y ^ tick & change, "glue4", "cnt0", "glue3")              # the line
c.glue(5, lambda tick, half, data: tick & half & data, "cnt0", "glue2", "fsm0.1")          # next bit
c.cnt(4, period=27, start="go0", en="glue5")                                               # 28 bits
c.cnt(5, period=383, start="go0", en="cnt4")                                               # 192 frames
c.cnt(3, period=7, start="go0", en="glue5")                                                # a byte
c.glue(6, lambda go, byte, empty: go | byte & (1 ^ empty), "go0", "cnt3", "txempty0")       # load
c.shr(0, lsb_first=1, load="glue6", shift="glue5", din=0)
c.pin(0, out="glue4", oe=1)
c = fit(c)


def half(sample, valid=0, user=0, status=0):
    bits = [sample >> i & 1 for i in range(24)] + [valid, user, status]
    return bits + [sum(bits) & 1]


def frames(samples):
    """Bytes for [(left, right), ...], 24 bits each."""
    bits = [b for left, right in samples for b in half(left) + half(right)]
    return [sum(b << i for i, b in enumerate(bits[n:n + 8])) for n in range(0, len(bits), 8)]


SAMPLES = [(0x100000 + 0x111 * n, 0xABC000 + n) for n in range(196)]
FILES = {"bytes": frames(SAMPLES)}
RATE = 240_000_000
CUT = True  # sigrok's decoder takes the time from the start of the record to the second edge as a pulse: no silence first
DECODE = "spdif:data=0"
# sigrok finds the cell length in the first half frame, so it reads from the right half of frame 0 on
WANT = [f"Audio 0x{SAMPLES[0][1]:x}"] + [w for n, (left, right) in enumerate(SAMPLES) if n for w in (
    "Preamble B" if n == 192 else "Preamble M", f"Audio 0x{left:x}", "V", "Preamble W", f"Audio 0x{right:x}", "V")]
