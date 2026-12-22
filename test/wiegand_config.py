"""Wiegand card reader in, D0 on pin4 and D1 on pin5, lane 2, for wiegand_tb.sv.
Both wires need pull-ups; most readers drive 5 V, so they need a level shifter too.

A pulse on D0 is a 0, one on D1 a 1, highest bit first. There is no clock and no length:
5 ms without a pulse ends the number. RX FIFO 2 gets every whole byte, and at the end the
last 8 bits once more, so that a number of any length arrives; parse() puts it together.
That fits 63 bits without reading in between. For a reader with more than 5 ms between
pulses raise QUIET.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

QUIET = 5  # ms


def parse(data, bits=26):
    """The number as an int. ValueError if this many bits do not match the bytes."""
    whole = bits // 8
    if bits < 8 or len(data) != whole + 1:
        raise ValueError(f"{len(data)} bytes are not {bits} bits")
    number, extra = int.from_bytes(data[:whole], "big"), bits % 8
    if data[-1] >> extra != number & 0xFF >> extra:
        raise ValueError("lost or extra bits")
    return number << extra | data[-1] & (1 << extra) - 1


def card26(number):
    """(facility, card) of the common 26-bit format, or ValueError if the parity is wrong."""
    if (number >> 13).bit_count() % 2 != 0 or (number & 0x1FFF).bit_count() % 2 != 1:
        raise ValueError("wrong parity")
    return number >> 17 & 0xFF, number >> 1 & 0xFFFF


c = Config()
c.cnt(6, period=59999, start="glue12", en=1)                             # 1 ms, from the last pulse
c.cnt(7, period=QUIET - 1, start="glue12", en="cnt6")
c.cnt(8, period=7, start="glue16", en="glue12")                          # 8 bits
c.glue(12, lambda zero, one: zero | one, "pin4.fall", "pin5.fall")       # shift
c.glue(13, lambda d1: 1 ^ d1, "pin5.level")                              # the bit
c.glue(14, lambda new, y, end: new | y & (1 ^ end), "glue12", "glue14", "glue16")  # a number has begun
c.glue(16, lambda quiet, y: quiet & y, "cnt7", "glue14")                 # it has ended
c.glue(15, lambda byte, end: byte | end, "cnt8", "glue16")               # save
c.shr(2, shift="glue12", din="glue13", push="glue15")

if __name__ == "__main__":
    n = 0b1_01111011_0011000000111001_0  # facility 123, card 12345
    n = n & ~(1 << 25) | ((n >> 13 & 0xFFF).bit_count() & 1) << 25
    n = n & ~1 | (n >> 1 & 0xFFF).bit_count() + 1 & 1
    assert card26(parse([n >> 18, n >> 10 & 0xFF, n >> 2 & 0xFF, n & 0xFF])) == (123, 12345)
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
