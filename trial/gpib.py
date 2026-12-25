"""GPIB (IEEE-488): the chip is the controller and the talker. It sends; it does not listen.

A shift register shows two of its bits at the same time: the one it would shift out, and through
its comparator any other. So five of them, none shifting, hold the 8 data wires, EOI and ATN, and
one FSM does the handshake: new byte, 2.2 us for the wires to settle, wait for NRFD high, DAV low,
wait for NDAC high, DAV high, wait for NDAC low. After the last byte every wire is let go.

The host queues five bytes for each GPIB byte, from lanes(), then GO 0. At most 8 GPIB bytes fit
at a time; queue more while it runs, or say go again.

Wires: DAV pin0, EOI pin1, DIO1 pin2, DIO3 to DIO5 pin3 to pin5, DIO7 pin6, DIO8 pin7,
DIO2 out0, ATN out1, IFC out2, DIO6 out3, REN out4, NRFD in0, NDAC in1.
An OUT is low until the settings are in, so until then IFC, REN and ATN are low (a controller
that clears the bus as it starts) and so are DIO2 and DIO6, which mean nothing while DAV is high.
Those two are driven both ways, so no other device may talk on this bus.
"""
from fit import Draft, fit

SETTLE = 132  # clocks: 2.2 us, as the last wires change 3 clocks after the first and need 2 us

c = Draft()
# FSM outputs: 0 DAV low, 1 next byte, 2 settling
c.fsm(0, ["go0", "txempty0", "cnt0", "in0.level", "in1.level", "glue1", "1"], {
    "idle":    ("go0", "more", 0),
    "more":    ("1", "txempty0", "let go", "next", 0),
    "next":    ("1", "settle", 0b010),
    "settle":  ("cnt0", "ready", 0b100),
    "ready":   ("in0.level", "valid", 0),          # NRFD high: every listener is ready
    "valid":   ("in1.level", "taken", 0b001),      # NDAC high: every listener has it
    "taken":   ("glue1", "more", 0),               # NDAC low again
    "let go":  ("1", "idle", 0b010),               # the FIFOs are empty: this loads all 1s
})
c.cnt(0, period=SETTLE - 1, en="fsm0.2")
c.glue(0, lambda load: load, "fsm0.1")                         # next byte, for all three blocks
c.glue(1, lambda ndac: 1 ^ ndac, "in1.level")
c.cross(0, "glue0")
c.glue(12, lambda load: load, "cross0")
c.glue(24, lambda load: load, "cross0")
for lane, load in ((0, "glue0"), (1, "glue0"), (2, "glue12"), (3, "glue12"), (4, "glue24")):
    c.shr(lane, load=load, match=0x40, mask=0x40)
c.glue(2, lambda bit: bit, "match0")                           # DIO2
c.glue(3, lambda bit: bit, "match1")                           # ATN
c.glue(13, lambda bit: bit, "match2")                          # DIO4
c.glue(14, lambda bit: bit, "match3")                          # DIO6
c.glue(25, lambda bit: bit, "match4")                          # DIO8
c.pin(0, out=0, oe="fsm0.0")                                   # DAV
c.pin(1, out="shr1", oe=1, open_drain=1)                       # EOI
c.pin(2, out="shr0", oe=1, open_drain=1)                       # DIO1
c.out(0, "glue2")
c.out(1, "glue3")
c.out(2, 1)                                                    # IFC: high from the start on
c.pin(3, out="shr2", oe=1, open_drain=1)                       # DIO3
c.pin(4, out="glue13", oe=1, open_drain=1)
c.pin(5, out="shr3", oe=1, open_drain=1)                       # DIO5
c.out(3, "glue14")
c.out(4, 0)                                                    # REN: low, the devices are remote
c.pin(6, out="shr4", oe=1, open_drain=1)                       # DIO7
c.pin(7, out="glue25", oe=1, open_drain=1)
c = fit(c)

UNL, DCL, LF = 0x3F, 0x14, 0x0A


def listen(address):
    return 0x20 | address


def lanes(items):
    """[(byte, is it a command, EOI with it)] -> a list of bytes for each of lanes 0 to 4.
    A wire is low for a 1: each lane's byte has the levels of two wires in its top two bits."""
    def pair(a, b):
        return (1 ^ a) << 7 | (1 ^ b) << 6 | 0x3F
    return [[pair(b >> 0 & 1, b >> 1 & 1) for b, cmd, eoi in items], [pair(eoi, cmd) for b, cmd, eoi in items],
            [pair(b >> 2 & 1, b >> 3 & 1) for b, cmd, eoi in items], [pair(b >> 4 & 1, b >> 5 & 1) for b, cmd, eoi in items],
            [pair(b >> 6 & 1, b >> 7 & 1) for b, cmd, eoi in items]]


assert lanes([(0x3F, 1, 0)]) == [[0x3F], [0xBF], [0x3F], [0x3F], [0xFF]]
MESSAGE = b"*RST"
BATCHES = [[(UNL, 1, 0), (listen(5), 1, 0)] + [(b, 0, 0) for b in MESSAGE] + [(LF, 0, 1)], [(UNL, 1, 0), (DCL, 1, 0), (UNL, 1, 0)]]
FILES = {"script": [n for batch in BATCHES for n in (len(batch), *[b for lane in lanes(batch) for b in lane],
                                                      *[x for item in batch for x in item])] + [0]}
RATE = 60_000_000
WIRES = 16
DECODE = "gpib:" + ":".join(f"{name}={n}" for n, name in enumerate(
    "dio1 dio2 dio3 dio4 dio5 dio6 dio7 dio8 eoi dav nrfd ndac ifc srq atn ren".split()))


def shown(b, cmd, eoi):
    name = {UNL: "UNL", DCL: "DCL", listen(5): "L5"}[b] if cmd else "LF" if b == LF else chr(b)
    return [f"gpib-1: {b:02X}", f"gpib-1: {name}", "gpib-1: EOI" if eoi else "gpib-1:  "]


# sigrok shows a byte when the next one begins, so never the last: that is why a second UNL ends the run.
# (Its option for the last byte, sample_total, makes this version of sigrok run for ever.)
WANT = [w for batch in BATCHES for item in batch for w in shown(*item)][:-3]
