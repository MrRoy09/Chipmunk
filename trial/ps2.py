"""PS/2: the chip is the keyboard. It gives the clock (12.5 kHz) on pin0 and the data on pin1.

The repository's PS/2 settings only listen to a keyboard, so the wire there is the
testbench's; here the chip makes it. For each byte the host queues two, from code(): start
bit, 8 bits, parity and stop bit, filled up with 1s, then GO 0. The data changes as the clock
rises and counts as it falls. The chip does not hear commands from the computer.
"""
from fit import Draft, fit

HALF = 2400  # clocks: 40 us

c = Draft()
c.cnt(0, period=HALF - 1, start="go0", en=1)
c.cnt(1, period=10, start="go0", en="glue2")                                    # 11 bits
c.cnt(2, period=7, start="go0", en="glue2")                                     # the first 8 of them
c.glue(0, lambda go, y, done: go | y & (1 ^ done), "go0", "glue0", "cnt1")      # busy
c.glue(1, lambda busy, y, tick: busy & (y ^ tick), "glue0", "glue1", "cnt0")    # clock low
c.glue(2, lambda tick, low: tick & low, "cnt0", "glue1")                        # the clock rises: next bit
c.glue(3, lambda go, byte, empty: go | byte & (1 ^ empty), "go0", "cnt2", "txempty0")  # load
c.shr(0, lsb_first=1, load="glue3", shift="glue2", din=1)
c.pin(0, out=0, oe="glue1")
c.pin(1, out="shr0", oe=1, open_drain=1)
c = fit(c)


def code(byte):
    bits = [0] + [byte >> i & 1 for i in range(8)] + [1 ^ bin(byte).count("1") & 1, 1] + [1] * 5
    return [sum(b << i for i, b in enumerate(bits[n:n + 8])) for n in (0, 8)]


assert code(0x1C) == [0x38, 0xFC]  # three 1s: the parity bit is 0
KEYS = [0x1C, 0xF0, 0x1C, 0xE0, 0x75]  # A down, A up, the start of "arrow up"
FILES = {"bytes": [b for k in KEYS for b in code(k)]}
RATE = 1_000_000
DECODE = "ps2:clk=0:data=1"
WANT = [w for k in KEYS for w in ("Start bit", f"Data: {k:02x}", "Parity OK", "Stop bit")]
