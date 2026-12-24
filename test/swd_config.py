"""SWD, the two-wire debug port of ARM chips, 5 MHz, lanes 0 and 1, for swd_tb.sv.
SWCLK pin0, SWDIO pin1 (with the usual pull-up).

Lane 0 has what to send and lane 1 when to: a 1 drives the wire, a 0 leaves it to the
target. Queue the same number of bytes in both, lane 1 first, then go0. RX FIFO 0 gets the
wire as it was at every rising clock.

A transfer goes in two parts, so the host can look at the answer in between:
request(), then ack(); if that is OK, read_part() and value(), or write_part().
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

OK, WAIT, FAULT = 1, 2, 4


def packed(bits):
    """[(level, drive), ...] -> (data bytes, drive bytes), lowest bit first."""
    assert len(bits) % 8 == 0
    return [[sum(b[k] << i for i, b in enumerate(bits[n:n + 8])) for n in range(0, len(bits), 8)] for k in (0, 1)]


def connect():
    """Line reset, the switch from JTAG to SWD, line reset, idle. Then read DPIDR, register 0."""
    bits = [1] * 56 + [0xE79E >> i & 1 for i in range(16)] + [1] * 56 + [0] * 8
    return packed([(b, 1) for b in bits])


def request(address, read, ap=0):
    a2, a3 = address >> 2 & 1, address >> 3 & 1
    bits = [0] * 4 + [1, ap, read, a2, a3, (ap + read + a2 + a3) & 1, 0, 1]
    return packed([(b, 1) for b in bits] + [(1, 0)] * 4)  # turnaround and 3 bits of answer


def ack(data):
    return data[1] >> 5 & 7


def read_part():
    return packed([(1, 0)] * 34 + [(0, 1)] * 6)  # 32 bits, parity, turnaround, idle


def value(data):
    v = int.from_bytes(bytes(data), "little")
    if (v & (1 << 33) - 1).bit_count() & 1:
        raise ValueError("parity error")
    return v & 0xFFFFFFFF


def write_part(v):
    return packed([(1, 0)] + [(v >> i & 1, 1) for i in range(32)] + [(v.bit_count() & 1, 1)] + [(0, 1)] * 6)


assert request(0, 1)[0][0] >> 4 | (request(0, 1)[0][1] & 15) << 4 == 0xA5  # read DPIDR, as in ARM's manual


def two_wire(half, lsb_first):
    """A clock on pin0 and data both ways on pin1: SHR 0 the data, SHR 1 when to drive it."""
    c = Config()
    c.cnt(0, period=half - 1, start="go0", en="glue2")
    c.cnt(3, period=7, start="go0", en="glue1")
    c.glue(10, lambda tick, clk: clk ^ tick, "cnt0", "glue10")                            # the clock
    c.glue(1, lambda tick, clk: tick & clk, "cnt0", "glue10")                            # shift
    c.glue(5, lambda a, b: a | b, "txempty0", "txempty1")                               # a queue is empty
    c.glue(2, lambda y, go, done, e: (1 ^ e) if go | done else y, "glue2", "go0", "cnt3", "glue5")  # busy
    c.glue(3, lambda go, done, e: (go | done) & (1 ^ e), "go0", "cnt3", "glue5")        # load both
    c.glue(4, lambda done: done, "cnt3")                                                # save
    c.glue(6, lambda d: d, "shr0")                                                      # data
    c.glue(7, lambda d: d, "shr1")                                                      # drive
    c.glue(11, lambda tick, clk, wire, y: wire if tick & (1 ^ clk) else y,
           "cnt0", "glue10", "pin1.level", "glue11")                                      # the wire at the rising clock
    c.shr(0, lsb_first=lsb_first, load="glue3", shift="glue1", din="glue11", push="glue4")
    c.shr(1, lsb_first=lsb_first, load="glue3", shift="glue1")
    c.pin(0, out="glue10", oe=1)
    c.pin(1, out="glue6", oe="glue7")
    return c


c = two_wire(6, 1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
