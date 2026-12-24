"""Hobby servo on pin0, for servo_tb.sv: a pulse of 1 to 2 ms every 20 ms. It needs no lane.
Write width() at any time; it counts from the next pulse. If a pulse begins between the two
bytes, that one pulse is up to 0.26 ms off.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config, address  # noqa: E402



def width(us, cnt=2):
    """Register writes for a pulse of this many microseconds."""
    if not 1 <= us < 20000:
        raise ValueError("a pulse has to fit in 20 ms")
    a = address("cnt", cnt)
    return [(a + 2, 65536 - us & 255), (a + 3, 65536 - us >> 8)]


c = Config()
c.cnt(0, period=59, en=1)                                       # 1 us
c.cnt(1, period=19999, en="cnt0")                               # 20 ms
c.cnt(2, period=65535, start_value=65536 - 1500, start="glue0", en="glue1")
c.glue(0, lambda frame: frame, "cnt1")
c.glue(1, lambda us: us, "cnt0")
c.glue(2, lambda start, y, end: start | y & (1 ^ end), "glue0", "glue2", "cnt2")
c.pin(0, out="glue2", oe=1)

assert [a for a, _ in width(1500, cnt=13)] == [0x20A, 0x20B]

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
