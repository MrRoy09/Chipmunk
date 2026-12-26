"""An SPI controller in all four modes, from the units of test/fabric_config.py's spi.

SCK pin0, MOSI pin1, chip select pin2, MISO in1, and a level that GO 1 turns over on out0 (it
starts low), for a reset or a data/command wire. Queue the bytes of a transfer, GO 0.

  half     half a period of SCK, in clocks
  mode     as usual: 0 and 1 rest low, 2 and 3 rest high; 0 and 2 sample on the first edge
  cs_high  the chip select is high during a transfer
  skip     the first so many bits get no clock, for lengths that are no multiple of 8
  sdio     one data wire for both ways, pin1: open drain, queue 1s where the device talks
"""
from fit import Draft, fit


def controller(half=5, mode=0, cs_high=0, skip=0, sdio=0):
    c = Draft()
    high = mode >> 1
    c.cnt(0, period=half - 1, start="go0", en="glue10")
    c.cnt(1, period=7, start="go0", en="glue1")
    c.glue(0, lambda tick, sck: sck ^ tick, "cnt0", "glue0")                                       # SCK, mode 0
    c.glue(1, lambda tick, sck: tick & sck, "cnt0", "glue0")                                       # shift
    c.glue(10, lambda b, go, done, e: (b | go) & (1 ^ (done & e)), "glue10", "go0", "cnt1", "txempty0")  # busy
    c.glue(3, lambda go, done, e: go | done & (1 ^ e), "go0", "cnt1", "txempty0")                  # load
    c.glue(8, lambda b, go, done, e: 1 ^ cs_high ^ (b | go) & (1 ^ (done & e)), "glue10", "go0", "cnt1", "txempty0")  # CS
    c.shr(0, load="glue3", shift="glue1", din="pin1.level" if sdio else "in1.level", push="cnt1")
    sck, cs = "glue0", "glue8"
    if skip:
        c.glue(5, lambda s: s, "glue8")  # SCK comes a clock late, and the select must outlast it
        c.glue(6, lambda s: s, "glue5")
        c.glue(7, lambda s: s, "glue6")
        cs = "glue7"
        c.cnt(2, period=skip - 1, start="go0", en="glue1")
        c.glue(11, lambda y, tick, go: (y | tick) & (1 ^ go), "glue11", "cnt2", "go0")
        c.glue(4, lambda s, on: high ^ (s & on), "glue0", "glue11")
        sck = "glue4"
    elif mode & 1:  # the other half of each bit, 4 clocks late: so CS and data come before the first edge
        c.glue(4, lambda b, s: high ^ (b & (1 ^ s)), "glue10", "glue0")
        c.glue(5, lambda s: s, "glue4")
        c.glue(6, lambda s: s, "glue5")
        c.glue(7, lambda s: s, "glue6")
        sck = "glue7"
    elif high:
        c.glue(4, lambda s: 1 ^ s, "glue0")
        sck = "glue4"
    c.pin(0, out=sck, oe=1)
    c.pin(1, out="shr0", oe=1, open_drain=sdio)
    c.pin(2, out=cs, oe=1, idle_high=1)
    c.glue(2, lambda y, go: y ^ go, "glue2", "go1")
    c.out(0, "glue2")
    return fit(c)
