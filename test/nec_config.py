"""NEC infrared remote control out on pin0, lane 0, for nec_tb.sv. Pin0 drives an infrared
LED through a transistor.

Queue address, address inverted, command, command inverted, then go0. The queue must not
be empty at go. Lowest bit first.

Everything is a multiple of T = 562.5 us: 16 T of light and 8 T dark, then for each bit
1 T of light and 1 T dark for a 0, 3 T dark for a 1. One more T of light ends the last bit.
"Light" is a 38 kHz square wave.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

T = 33750  # clocks

c = Config()
c.cnt(0, period=T - 1, start="go0", en=1)             # T
c.cnt(1, period=7, start="go0", en="cnt0")            # 8 T, for the start
c.cnt(2, period=7, start="go0", en="glue0")           # 8 bits
c.cnt(3, period=788, en=1)                            # half a period of 38 kHz
# FSM outputs: 0 light, 1 the end of this T decides about the bit
c.fsm(0, ["go0", "cnt0", "cnt1", "glue5", "glue7"], {
    "idle":    ("go0", "start 1", 0b00),
    "start 1": ("cnt1", "start 2", 0b01),
    "start 2": ("cnt1", "start 3", 0b01),
    "start 3": ("cnt1", "light", 0b00),
    "light":   ("cnt0", "glue7", "idle", "dark", 0b01),
    "dark":    ("cnt0", "glue5", "dark 2", "light", 0b10),
    "dark 2":  ("cnt0", "dark 3", 0b00),
    "dark 3":  ("cnt0", "light", 0b00),
})
c.glue(0, lambda tick, bit: tick & bit, "cnt0", "fsm0.1")                                # shift
c.glue(1, lambda go, done, e: go | done & (1 ^ e), "go0", "cnt2", "txempty0")            # load
c.glue(7, lambda done, e, last, go: (done & e | last) & (1 ^ go), "cnt2", "txempty0", "glue7", "go0")  # that was the last bit
c.glue(3, lambda tick, y: tick ^ y, "cnt3", "glue3")                                     # 38 kHz
c.glue(2, lambda light, wave: light & wave, "fsm0.0", "glue3")                           # the LED
c.glue(5, lambda d: d, "shr0")                                                           # the bit, for the FSM
c.shr(0, lsb_first=1, load="glue1", shift="glue0")
c.pin(0, out="glue2", oe=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
