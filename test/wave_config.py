"""A wave player on pin0 (lane 0) and a wave recorder on in2 (lane 2), for wave_tb.sv.

For slow codes that no other settings file covers: the host works out the wire as a row of
levels, one per cell of time, and the chip puts them out with exact timing. The recorder does
the opposite. host/waves.py has the codes, and in LISTEN the cell and quiet time to record each.

Player: push packed levels, there is no go. Between messages the wire rests. Push without a
pause, a byte lasts 8 cells. Recorder: it starts at the first edge, looks at the middle of
each cell and stops at a whole byte after 32 (or quiet=) cells without an edge, so the
FIFO stays empty on a quiet wire. The resting level before the first edge is not in the bytes.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402


def player(c, cell, rest=1, open_drain=0, carrier=None):
    """cell and carrier (half a period) in clocks. With a carrier, a 1 is a burst of it."""
    c.cnt(0, period=cell - 1, en=1)
    c.cnt(1, period=7, en="cnt0")                                                # 8 cells
    c.glue(0, lambda tick: tick, "cnt0")                                         # shift
    c.glue(1, lambda done, e: done & (1 ^ e), "cnt1", "txempty0")                # load
    c.shr(0, load="glue1", shift="glue0", din=rest)
    # The SHR starts out as 1s: keep them off the wire until they are gone. The last one still shows for a clock.
    if carrier:
        c.glue(4, lambda done, y: done | y, "cnt1", "glue4")
        c.cnt(2, period=carrier - 1, en=1)
        c.glue(2, lambda tick, y: y ^ tick, "cnt2", "glue2")
        c.glue(3, lambda d, y, on: d & y & on, "shr0", "glue2", "glue4")
        c.pin(0, out="glue3", oe=1)
    else:
        c.glue(3, lambda done, y: done | y, "cnt1", "glue3")
        c.pin(0, out="shr0", oe="glue3", open_drain=open_drain)


def recorder(c, cell, quiet=32):
    """quiet, in cells, has to be more than the longest time without an edge inside a message."""
    c.cnt(6, period=cell - 1, start_value=cell // 2, start="glue12", en="glue13")
    c.cnt(7, period=7, start="glue12", en="cnt6")                                # 8 cells
    c.cnt(8, period=quiet - 1, start="glue14", en="glue19")                             # quiet cells
    c.glue(14, lambda rise, fall: rise | fall, "in2.rise", "in2.fall")           # an edge
    c.glue(12, lambda edge, on: edge & (1 ^ on), "glue14", "glue13")             # begin
    c.glue(13, lambda begin, y, done, quiet: begin | y & (1 ^ (done & quiet)), "glue12", "glue13", "cnt7", "glue15")  # on
    c.glue(19, lambda tick: tick, "cnt6")
    c.glue(15, lambda tick, y, edge: (tick | y) & (1 ^ edge), "cnt8", "glue15", "glue14")  # quiet
    c.shr(2, shift="cnt6", din="in2.level", push="cnt7")


play, listen, c = Config(), Config(), Config()
player(play, 60)
recorder(listen, 60)
player(c, 60, rest=0)
recorder(c, 60)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
