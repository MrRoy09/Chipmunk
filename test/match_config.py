"""A UART listener that keeps only the bytes it is asked for, for match_tb.sv and test.py.

115200 baud on in0, lane 1. The SHR's comparator looks at each byte as it completes:
  - RX FIFO 1 only gets the bytes that match
  - pin0 pulses for one clock at each of them
  - pin1 is high while the last byte on the wire was a match
`listener(0x50, 0xF0)` keeps every byte whose upper half is 5. That is how a device on a
shared wire hears only what is addressed to it, and the host is not woken for the rest.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402


def listener(value, mask=0xFF):
    c = Config()
    # The receiver of fabric_config.py, up to "a byte is complete".
    c.glue(5, lambda fall, busy: fall & (1 ^ busy), "in0.fall", "glue9")                  # start
    c.glue(9, lambda start, b, done: start | b & (1 ^ done), "glue5", "glue9", "cnt3")  # busy
    c.glue(7, lambda done: done, "cnt3")                                                # a byte is complete
    c.cnt(2, period=519, start_value=260, start="glue5", en="glue9")
    c.cnt(3, period=8, start="glue5", en="cnt2")
    # New: only a complete byte that matches is kept.
    c.glue(10, lambda done, match: done & match, "glue7", "match1")
    c.shr(1, lsb_first=1, shift="cnt2", din="in0.level", push="glue10", match=value, mask=mask)
    # The same decision in an FSM: one row waits for a byte and checks it.
    c.fsm(2, ["glue7", "match1"], {
        "other": ("glue7", "match1", "mine", "other", 0),
        "mine":  ("glue7", "match1", "mine", "other", 1),
    })
    c.pin(0, out="glue10", oe=1)
    c.pin(1, out="fsm2.0", oe=1)
    return c


c = listener(0x50, 0xF0)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
