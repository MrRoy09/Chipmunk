"""LPC, the bus between a PC's chipset and its slow parts: the chip is the chipset and reads an I/O port and a byte of the
BIOS. LCLK at 15 MHz (33 is the most), LFRAME and four data wires that go both ways; the chip hears the answer."""
import waves
from fit import Draft, fit
from lanes import script

c = Draft()
c.cnt(0, period=1, start="go0", en=1)
c.glue(0, lambda t, y: y ^ t, "cnt0", "glue0")                                            # half a cell
c.glue(8, lambda y: 1 ^ y, "glue0")                                                       # LCLK
c.glue(1, lambda t, y: t & y, "cnt0", "glue0")                                            # a cell ends
c.cnt(1, period=7, start="go0", en="glue1")
c.glue(2, lambda t, on: t & on, "glue1", "glue4")                                         # shift
c.glue(3, lambda done, e, on: done & (1 ^ e) & on, "cnt1", "txempty0", "glue4")           # load
c.glue(4, lambda go, y, done, e: go | y & (1 ^ (done & e)), "go0", "glue4", "cnt1", "txempty0")  # on
c.shr(0, load="glue3", shift="glue2", din=1)                                              # LFRAME
c.shr(1, load="glue3", shift="glue2", din=1)                                              # 1: let LAD go
c.glue(5, lambda v: v, "shr1")
for n, g in enumerate((2, 3, 5)):
    c.cross(n, f"glue{g}")
for block, g in ((1, 12), (2, 24)):
    c.glue(g, lambda v: v, "cross0")
    c.glue(g + 1, lambda v: v, "cross1")
    c.glue(g + 2, lambda v: 1 ^ v, "cross2")
    c.cnt(6 * block, period=7, start=f"glue{g + 1}", en=f"glue{g}")
    for lane in (2 * block, 2 * block + 1):
        pin = 3 * block + lane % 2
        c.shr(lane, load=f"glue{g + 1}", shift=f"glue{g}", din=f"pin{pin}.level", push=f"cnt{6 * block}")
        c.pin(pin, out=f"shr{lane}", oe=f"glue{g + 2}")
c.pin(0, out="shr0", oe=1)
c.out(0, "glue8")
c = fit(c)


def read(kind, address, digits, value, idle):
    """(LFRAME, let go, LAD) in every clock."""
    clocks = [(1, 0, 15)] * idle + [(0, 0, 0), (1, 0, kind)] + [(1, 0, address >> 4 * n & 15) for n in range(digits - 1, -1, -1)] + [(1, 0, 15)]
    answer = len(clocks) + 1  # after one clock that nobody drives
    clocks += [(1, 1, 15)] * 8
    rows = [[f for f, z, d in clocks], [z for f, z, d in clocks]] + [[d >> k & 1 for f, z, d in clocks] for k in range(4)]
    # The target answers half a clock before the chip looks: a cell takes in the level of the next one.
    heard = [(2 + k, answer - 1 + n, v >> k & 1) for n, v in enumerate((0, value & 15, value >> 4)) for k in range(4)]
    return [waves.pack(r, 1) for r in rows], 5, heard


BENCH, FILES, WIRES = "lpc", script(read(0b0000, 0x0064, 4, 0x1C, 1), read(0b0100, 0xFFFFFFF0, 8, 0xEA, 5)), 16
RATE = 120_000_000
DECODE = "lpc:lframe=0:lclk=8:lad0=3:lad1=4:lad2=6:lad3=7"
WANT = ["Start of cycle for a target", "Cycle type: I/O read", "Address: 0x0064", "TAR, cycle 0: 1111", "TAR, cycle 1: 1111", "SYNC, cycle 0: 0000", "DATA: 0x1c", "TAR, cycle 0: 1111", "TAR, cycle 1: 1111",
        "Start of cycle for a target", "Cycle type: Memory read", "Address: 0xfffffff0", "SYNC, cycle 0: 0000", "DATA: 0xea", "TAR, cycle 1: 1111"]
