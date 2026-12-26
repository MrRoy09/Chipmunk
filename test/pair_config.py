"""A wave player for two wires that change together, pin0 and pin1, lanes 0 and 1, for pair_tb.sv.

As the player of wave_config.py: push packed levels, the same number of bytes to both lanes,
there is no go. A byte starts on both wires at once, when both lanes have one. As the pins
switch on, 8 cells after the start of the block, both show a 1 for one clock. host/waves.py has the codes: TM1637 displays, ARINC 429 and MIL-STD-1553. They only send.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402



def pair(cell, rest=0, open_drain=0):
    c = Config()
    c.cnt(0, period=cell - 1, en=1)
    c.cnt(1, period=7, en="cnt0")                                                 # 8 cells
    c.glue(0, lambda tick: tick, "cnt0")                                          # shift
    c.glue(1, lambda done, a, b: done & (1 ^ a) & (1 ^ b), "cnt1", "txempty0", "txempty1")  # load both
    c.glue(3, lambda done, y: done | y, "cnt1", "glue3")                          # the 1s of the reset are gone
    for i in (0, 1):
        c.shr(i, load="glue1", shift="glue0", din=rest)
        c.pin(i, out=f"shr{i}", oe="glue3", open_drain=open_drain)
    return c


c = pair(30)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
