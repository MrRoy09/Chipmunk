"""SSI absolute encoder, 500 kHz, lane 0, for ssi_tb.sv. Clock pin0, data pin1, both through
RS-422 converters.

Queue 4 bytes of anything for up to 31 bits, then go0. RX FIFO 0 gets 4 bytes, see
position(). Leave 30 us between readings.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402



def position(data, bits, gray=True):
    """The first bit is the idle level, then the position, highest bit first."""
    v = int.from_bytes(bytes(data), "big") >> (8 * len(data) - 1 - bits) & (1 << bits) - 1
    shift = bits
    while gray and shift > 1:
        shift = (shift + 1) // 2
        v ^= v >> shift
    return v


assert [position([0x80 | (i ^ i >> 1) << 3], 4) for i in range(16)] == list(range(16))


def reader(half):
    """A clock that rests high, and data taken just before each rising edge changes it."""
    c = Config()
    c.cnt(0, period=half - 1, start="go0", en="glue7")
    c.cnt(1, period=7, start="go0", en="glue1")
    c.glue(0, lambda tick, clk: clk ^ tick, "cnt0", "glue0")                              # the clock, upside down
    c.glue(1, lambda tick, clk: tick & clk, "cnt0", "glue0")                              # shift
    c.glue(7, lambda y, go, done, e: (1 ^ e) if go | done else y, "glue7", "go0", "cnt1", "txempty0")  # busy
    c.glue(3, lambda go, done, e: (go | done) & (1 ^ e), "go0", "cnt1", "txempty0")       # load
    c.glue(4, lambda done: done, "cnt1")                                                  # save
    c.glue(5, lambda clk: 1 ^ clk, "glue0")                                               # it rests high
    c.shr(0, load="glue3", shift="glue1", din="pin1.level", push="glue4")
    c.pin(0, out="glue5", oe=1, idle_high=1)
    return c


c = reader(60)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
