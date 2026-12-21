"""WS2812 LED strip on pin0, lane 0, for ws2812_tb.sv and test.py.

Queue green, red, blue for each LED, then go0. Keep the FIFO from running empty
until the last byte: an empty FIFO ends the frame. Then leave the strip alone for
280 us so that it shows the colours.

Each bit is three slots: high, the bit itself, low. The lengths fit both the
original WS2812B (T1L 300-600 ns) and the V5 (T1L at least 580 ns):
  0 = 350 ns high, 933 ns low     1 = 700 ns high, 583 ns low
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

SLOT, LOW = 21, 35  # clocks

c = Config()
# Slot timer, stopped at 0 when idle. "next" restarts it from start_value (below
# zero, so it wraps) two clocks into the low slot, which makes that slot longer.
c.cnt(0, period=SLOT - 1, start_value=(SLOT + 1 - LOW) % 65536, start="glue0", en="fsm0.2")
c.cnt(1, period=7, start="go0", en="glue0")  # 8 bits
# FSM outputs: 0 high, 1 the bit, 2 running
c.fsm(0, ["go0", "cnt0", "txempty0", "glue2"], {
    "idle": ("go0", "txempty0", "idle", "high", 0b000),
    "high": ("cnt0", "bit", 0b101),
    "bit":  ("cnt0", "low", 0b110),
    "low":  ("cnt0", "glue2", "idle", "high", 0b100),
})
c.glue(0, lambda tick, bit: tick & bit, "cnt0", "fsm0.1")                              # next
c.glue(1, lambda go, done, e: (go | done) & (1 ^ e), "go0", "cnt1", "txempty0")        # load
c.glue(2, lambda done, e, last, high: (done & e | last) & (1 ^ high),
       "cnt1", "txempty0", "glue2", "fsm0.0")                                          # that was the last bit
c.glue(3, lambda high, bit, d: high | bit & d, "fsm0.0", "fsm0.1", "shr0")             # the wire
c.shr(0, load="glue1", shift="glue0")
c.pin(0, out="glue3", oe=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
