"""DCC for model railways out on pin0, lane 0, for dcc_tb.sv. Pin0 is the direction input
of the booster that drives the track.

Push the bytes of packet(); there is no go. The track also gets its power from this signal,
so it never stops: with nothing queued it sends 1s. Push a packet without a pause.

A 1 is 58 us one way and 58 us the other, a 0 twice as long each.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

T = 58 * 60  # clocks


def packet(*data):
    """Address and instruction bytes, with preamble and check byte, filled up with 1s."""
    check = 0
    for b in data:
        check ^= b
    bits = "1" * 16 + "".join(f"0{b:08b}" for b in (*data, check)) + "1"
    bits += "1" * (-len(bits) % 8)
    return [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]


c = Config()
c.cnt(0, period=T - 1, en=1)
c.cnt(1, period=7, en="glue0")  # 8 bits
# FSM outputs: 0 the bit ends here, 1 it ends here if it is a 1, 2 the wire
c.fsm(0, ["cnt0", "glue1"], {
    "one way":   ("cnt0", "glue1", "other way", "more", 0b100),
    "more":      ("cnt0", "other way", 0b100),
    "other way": ("cnt0", "glue1", "one way", "rest", 0b010),
    "rest":      ("cnt0", "one way", 0b001),
})
c.glue(0, lambda tick, maybe, bit, end: tick & (maybe & bit | end), "cnt0", "fsm0.1", "shr0", "fsm0.0")  # shift
c.glue(1, lambda d: d, "shr0")                                       # the bit, for the FSM
c.glue(2, lambda done, e: done & (1 ^ e), "cnt1", "txempty0")        # load
c.shr(0, load="glue2", shift="glue0", din=1)
c.pin(0, out="fsm0.2", oe=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
