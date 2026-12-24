"""DALI lighting control out on pin0, lane 0, for dali_tb.sv. Pin0 drives a DALI bus
interface: 1 is the resting level of the bus.

Queue address and command, then go0. Afterwards leave the bus alone for 13.5 ms, or 9.2 ms
after a lamp's answer. It only sends; it does not hear answers.

1200 baud Manchester code: a 1 is low, then high; a 0 is high, then low. A frame is a 1 to
start, 16 bits, highest first, and then rest.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

HALF = 25000  # clocks, half a bit

c = Config()
c.cnt(0, period=HALF - 1, start="go0", en=1)
c.cnt(1, period=7, start="go0", en="glue1")  # ticks as the last bit of a byte begins
# FSM outputs: 0 the SHR decides, 1 the level, or second half, 2 a bit ends after this
c.fsm(0, ["go0", "txempty0", "cnt0", "glue0"], {
    "idle":     ("go0", "txempty0", "idle", "start 1", 0b010),
    "start 1":  ("cnt0", "start 2", 0b000),
    "start 2":  ("cnt0", "first", 0b110),
    "first":    ("cnt0", "second", 0b001),
    "second":   ("cnt0", "glue0", "idle", "first", 0b111),
})
c.glue(3, lambda go, done, y, load: go | done | y & (1 ^ load), "go0", "cnt1", "glue3", "glue2")  # a byte is due
c.glue(1, lambda tick, end: tick & end, "cnt0", "fsm0.2")                                         # shift
c.glue(2, lambda tick, end, due, e: tick & end & due & (1 ^ e), "cnt0", "fsm0.2", "glue3", "txempty0")  # load
c.glue(0, lambda due, e: due & e, "glue3", "txempty0")                                            # last bit
# The FSM moves one clock before the SHR; these two keep it in step, so the wire has no glitch.
c.glue(4, lambda v: v, "fsm0.0")
c.glue(5, lambda v: v, "fsm0.1")
c.glue(6, lambda data, level, d: 1 ^ d ^ level if data else level, "glue4", "glue5", "shr0")      # the wire
c.shr(0, load="glue2", shift="glue1")
c.pin(0, out="glue6", oe=1, idle_high=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
