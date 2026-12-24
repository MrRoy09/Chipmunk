"""DShot600 to a motor controller (ESC) on pin0, lane 0, for dshot_tb.sv.

Queue the two bytes of frame(), then go0. Leave the wire alone for 2 us or more between
frames, and repeat them all the time: a motor controller stops when they stop.

A bit takes 1.667 us, high for 37% of it for a 0 and 74% for a 1 (nominal 37.5 and 75).
It is the WS2812 machine with other times; see ws2812_config.py for how it works. For
DShot300 double SLOT and LOW, for DShot150 double them again.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

SLOT, LOW = 37, 26  # clocks


def frame(throttle, telemetry=0):
    """throttle 48 to 2047, 0 to stop; 1 to 47 are commands."""
    if not 0 <= throttle < 2048:
        raise ValueError("throttle is 11 bits")
    v = throttle << 1 | telemetry
    v = v << 4 | (v ^ v >> 4 ^ v >> 8) & 15
    return [v >> 8, v & 0xFF]


assert frame(1046) == [0x82, 0xC6]  # the usual worked example

c = Config()
c.cnt(0, period=SLOT - 1, start_value=(SLOT + 1 - LOW) % 65536, start="glue0", en="fsm0.2")
c.cnt(1, period=7, start="go0", en="glue0")  # 8 bits
# FSM outputs: 0 high, 1 the bit, 2 running
c.fsm(0, ["go0", "cnt0", "txempty0", "glue5"], {
    "idle": ("go0", "txempty0", "idle", "high", 0b000),
    "high": ("cnt0", "bit", 0b101),
    "bit":  ("cnt0", "low", 0b110),
    "low":  ("cnt0", "glue5", "idle", "high", 0b100),
})
c.glue(0, lambda tick, bit: tick & bit, "cnt0", "fsm0.1")                              # next
c.glue(1, lambda go, done, e: (go | done) & (1 ^ e), "go0", "cnt1", "txempty0")        # load
c.glue(5, lambda done, e, last, high: (done & e | last) & (1 ^ high),
       "cnt1", "txempty0", "glue5", "fsm0.0")                                          # that was the last bit
c.glue(3, lambda high, bit, d: high | bit & d, "fsm0.0", "fsm0.1", "shr0")             # the wire
c.shr(0, load="glue1", shift="glue0")
c.pin(0, out="glue3", oe=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
