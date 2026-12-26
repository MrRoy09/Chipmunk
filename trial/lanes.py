"""Many wires that change together. Two players, both for trial/lanes_tb.sv: queue lanes 5 to 1 and then
lane 0, whose byte tells that all have one, and GO 0 once the queue is full or has everything.

  serial()  up to six wires, each with its own row of levels, one per cell (as test/pair_config.py for two)
  hold()    up to twelve wires that change once a step: a shift register shows two of its bits, as in gpib.py
"""
from fit import Draft


def serial(c, cell, rest=(1,) * 6, lanes=6, hear=()):
    """Shifts all lanes. Leaves GLUE 8 to 11, 15 to 23 and 27 to 35 with drive().
    hear: pins; the lane of the same number takes in the pin's level at the end of every cell while it shifts
    out, and gives a byte
    before the first cell and one for each it sends: a bit that means nothing, then cells 0 to 6. Cell 7 is lost."""
    c.cnt(0, period=cell - 1, start="go0", en=1)
    c.cnt(1, period=7, start="go0", en="cnt0")
    c.glue(0, lambda tick, on: tick & on, "cnt0", "glue2")                                    # shift
    c.glue(1, lambda done, e, on: done & (1 ^ e) & on, "cnt1", "txempty0", "glue2")           # load
    c.glue(2, lambda go, y, done, e: go | y & (1 ^ (done & e)), "go0", "glue2", "cnt1", "txempty0")  # on
    c.cross(0, "glue0")
    c.cross(1, "glue1")
    for a, b in ((3, 0), (4, 3), (5, 1), (6, 5)):  # block 0 waits for the others: two clocks
        c.glue(a, lambda v: v, f"glue{b}")
    for block, shift, load in ((0, "glue4", "glue6"), (1, "glue12", "glue13"), (2, "glue24", "glue25")):
        if block:
            c.glue(12 * block, lambda v: v, "cross0")
            c.glue(12 * block + 1, lambda v: v, "cross1")
        for lane in (2 * block, 2 * block + 1):
            if lane in hear:
                c.cnt(6 * block + 2, period=7, start=load, en=shift)
                c.shr(lane, load=load, shift=shift, din=f"pin{lane}.level", push=f"cnt{6 * block + 2}")
            elif lane < lanes:
                c.shr(lane, load=load, shift=shift, din=rest[lane])


def drive(c, wires, open_drain=()):
    """{pin: lane}: the pins let go until the first load, as the shift registers start out as 1s."""
    for block, load, on in ((0, "glue6", 7), (1, "glue13", 14), (2, "glue25", 26)):
        mine = {p: s for p, s in wires.items() if p // 3 == block}
        if mine:
            c.glue(on, lambda load, y: load | y, load, f"glue{on}")
            for pin, lane in mine.items():
                c.pin(pin, out=f"shr{lane}", oe=f"glue{on}", open_drain=int(pin in open_drain))


def hold(c, load="glue0"):
    """Wire w of 12 is WIRE[w]; its level is bit 7 (even w) or 6 (odd w) of the byte for lane w // 2."""
    c.cross(0, load)
    c.glue(1, lambda v: v, load)
    c.glue(2, lambda v: v, "glue1")
    c.glue(12, lambda v: v, "cross0")
    c.glue(24, lambda v: v, "cross0")
    for lane in range(6):
        c.shr(lane, load=("glue2", "glue12", "glue24")[lane // 2], match=0x40, mask=0x40)
        for bit, source in enumerate((f"shr{lane}", f"match{lane}")):
            c.glue(int(WIRE[2 * lane + bit][4:]), lambda v: v, source)


WIRE = [f"glue{n}" for n in (3, 4, 5, 6, 13, 14, 15, 16, 25, 26, 27, 28)]


def steps(c, step):
    """The rest for hold(): one item every `step` clocks. GLUE 10 is a strobe, high in the second half of each step."""
    c.cnt(0, period=step // 2 - 1, start="go0", en=1)
    c.glue(7, lambda tick, y, go: (y ^ tick) & (1 ^ go), "cnt0", "glue7", "go0")              # second half
    c.glue(8, lambda tick, half: tick & half, "cnt0", "glue7")                                # a step ends
    c.glue(0, lambda end, on, e: end & on & (1 ^ e), "glue8", "glue9", "txempty0")            # load
    c.glue(9, lambda go, y, end, e: go | y & (1 ^ (end & e)), "go0", "glue9", "glue8", "txempty0")  # on
    c.glue(11, lambda load, y, end: load | y & (1 ^ end), "glue0", "glue11", "glue8")         # a level is out
    c.glue(10, lambda half, out: half & out, "glue7", "glue11")
    hold(c)


def script(*messages, us=100):
    """messages: a list of six (or fewer) rows of bytes, one row per lane; or (rows, us to wait, what must be heard),
    that is (lane, cell, level) and so on."""
    out = []
    for m in messages:
        rows, wait, heard = m if isinstance(m, tuple) else (m, us, [])
        assert len({len(r) for r in rows}) == 1
        assert all(cell % 8 != 7 for lane, cell, level in heard)
        out += [len(rows[0]), *[b for group in zip(*rows) for b in reversed(group)], wait, len(heard), *[n for h in heard for n in h]]
    return {"script": out + [0xFFFF]}


def levels(items):
    """For hold(): items are 12 levels each -> rows for script()."""
    return [[i[2 * n] << 7 | i[2 * n + 1] << 6 for i in items] for n in range(6)]


__all__ = ["Draft", "WIRE", "drive", "hold", "levels", "script", "serial", "steps"]
