"""PS/2 keyboard or mouse in, clock pin4, data pin5, lane 2, for ps2_tb.sv.
Both wires need pull-ups. It only listens; it cannot send commands to the device.

The device supplies the clock (10 to 16.7 kHz) and data counts on its falling edges:
a 0, 8 data bits lowest first, odd parity, a 1. RX FIFO 2 gets two bytes for each: the
data, and two bits later the same register again, now with parity and the last bit on
top. check() compares them.

A clock that stops for 200 us means the next edge starts a new byte, so a lost edge
costs one byte and no more. It also needs that much quiet once after setup: a byte that
comes sooner is damaged.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402


def check(data, again):
    """The byte, or ValueError if anything about it is wrong."""
    if again >> 7 != 1 or (data.bit_count() + (again >> 6)) & 1 != 1 or again & 0x3F != data >> 2:
        raise ValueError("damaged byte")
    return data


# 0x1C: three 1s, so parity 0; then a flipped parity bit must be refused
assert check(0x1C, 0b10_000111) == 0x1C
try:
    check(0x1C, 0b11_000111)
except ValueError:
    pass
else:
    raise AssertionError("check() took a wrong parity")

c = Config()
c.cnt(6, period=11999, start="pin4.fall", en=1)                       # 200 us without an edge
c.cnt(7, period=10, start_value=2, start="cnt6", en="pin4.fall")      # ticks at edge 9 of 11
c.cnt(8, period=10, start="glue12", en="pin4.fall")                    # ticks at edge 11
c.glue(12, lambda quiet: quiet, "cnt6")
c.glue(13, lambda nine, eleven: nine | eleven, "cnt7", "cnt8")         # save
c.shr(2, lsb_first=1, shift="pin4.fall", din="pin5.level", push="glue13")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
