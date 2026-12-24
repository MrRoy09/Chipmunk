"""LIN commander, 19200 baud, lanes 0 and 1, for lin_tb.sv. Pin0 is TXD and in0 RXD of a LIN
transceiver.

For each frame: go0 first, then push header() and, to send data, the data and checksum().
To read, push only the header; the responder adds the rest. go sends the break (14 bits)
and 10 bits of rest, bytes wait for that to end. RX FIFO 1 gets everything on the bus: 0
for the break, 0x55, the protected identifier, the data, the checksum. Read while a long
frame runs, the FIFO holds 8. Let a frame end before the next go.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

BIT = 3125  # clocks


def header(ident):
    """The sync byte and the identifier with its two parity bits."""
    if not 0 <= ident < 64:
        raise ValueError("an identifier has 6 bits")
    b = [ident >> i & 1 for i in range(6)]
    return [0x55, ident | (b[0] ^ b[1] ^ b[2] ^ b[4]) << 6 | (1 ^ b[1] ^ b[3] ^ b[4] ^ b[5]) << 7]


def checksum(data, protected=None):
    """LIN 2.x counts the protected identifier too; LIN 1.x and identifiers 60 and 61 do not."""
    total = sum(data) + (protected or 0)
    while total > 255:
        total = (total & 255) + (total >> 8)
    return 255 - total


assert header(0) == [0x55, 0x80] and header(0x3C)[1] == 0x3C and header(0x3D)[1] == 0x7D
assert checksum([0x4A, 0x55, 0x93, 0xE5]) == 0xE6  # the example in the LIN specification

c = Config()
c.cnt(0, period=BIT - 1, start="go0", en=1)                  # bit time
c.cnt(1, period=9, start_value=65532, start="go0", en="cnt0")  # byte time; 14 bits the first time
# FSM outputs: 0 hold the wire low, 1 bytes may start
c.fsm(0, ["go0", "cnt1"], {
    "send":  ("go0", "break", 0b10),
    "break": ("cnt1", "rest", 0b01),
    "rest":  ("cnt1", "send", 0b10),
})
c.glue(0, lambda tick, e, may: tick & (1 ^ e) & may, "cnt1", "txempty0", "fsm0.1")   # load
c.glue(1, lambda d, low: d & (1 ^ low), "shr0", "fsm0.0")                            # the wire
c.shr(0, lsb_first=1, start_bit=1, load="glue0", shift="cnt0", din=1)
c.pin(0, out="glue1", oe=1, idle_high=1)
# The UART receiver of fabric_config.py at this speed
c.glue(5, lambda fall, busy: fall & (1 ^ busy), "in0.fall", "glue9")                 # start
c.glue(9, lambda start, b, done: start | b & (1 ^ done), "glue5", "glue9", "cnt3")   # busy
c.glue(7, lambda done: done, "cnt3")                                                 # save
c.cnt(2, period=BIT - 1, start_value=BIT // 2, start="glue5", en="glue9")
c.cnt(3, period=8, start="glue5", en="cnt2")
c.shr(1, lsb_first=1, shift="cnt2", din="in0.level", push="glue7")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
