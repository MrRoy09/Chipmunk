"""The serial bus of Commodore's computers and disk drives: the chip is the computer, opens a file on drive 8 and lets
go. Three open-drain wires. CLK and DATA are a handshake: the chip waits until the drive is ready for each byte
and until it has it, and tells the last one by waiting (EOI), which the drive answers.

GO 1 turns ATN over and GO 2 whether the chip holds the bus. The FIFO must have all of a message at once, as
the byte that empties it is the last.
"""
from fit import Draft, fit

c = Draft()
CLK, SEND, LOAD, SHIFT = 1, 2, 4, 8
c.cnt(0, period=1199, en=1)  # 20 us
c.fsm(0, ["glue0", "in0.level", "glue1", "cnt0", "glue2", "glue3", "1"], {
    "idle":  ("glue0", "load", CLK),                 # a byte waits
    "load":  ("1", "ready", CLK | LOAD),
    "ready": ("in0.level", "last?", 0),              # CLK free: the drive lets DATA go once it is ready
    "last?": ("1", "glue2", "eoi 1", "pre", 0),
    "eoi 1": ("glue1", "eoi 2", 0),                  # wait until the drive has seen that nothing comes
    "eoi 2": ("in0.level", "pre", 0),
    "pre":   ("cnt0", "pre 2", 0),
    "pre 2": ("cnt0", "low 1", 0),
    "low 1": ("cnt0", "low 2", CLK | SEND),
    "low 2": ("cnt0", "low 3", CLK | SEND),
    "low 3": ("cnt0", "low 4", CLK | SEND),
    "low 4": ("cnt0", "high 1", CLK | SEND),
    "high 1": ("cnt0", "high 2", SEND),
    "high 2": ("cnt0", "shift", SEND),
    "shift": ("1", "wait", CLK | SEND | SHIFT),
    "wait":  ("1", "wait 2", CLK | SEND),
    "wait 2": ("1", "glue3", "free", "low 1", CLK | SEND),
    "free":  ("cnt0", "free 2", CLK),                # until the chip's own last bit has left the wire
    "free 2": ("cnt0", "taken?", CLK),
    "taken?": ("glue1", "gap 1", CLK),               # the drive pulls DATA low: it has the byte
    "gap 1": ("cnt0", "gap 2", CLK),
    "gap 2": ("cnt0", "gap 3", CLK),
    "gap 3": ("cnt0", "gap 4", CLK),
    "gap 4": ("cnt0", "gap 5", CLK),
    "gap 5": ("cnt0", "idle", CLK),
})
c.glue(0, lambda e: 1 ^ e, "txempty0")
c.glue(1, lambda d: 1 ^ d, "in0.level")
c.glue(2, lambda e, atn: e & (1 ^ atn), "txempty0", "glue4")                              # that was the last byte
c.cnt(1, period=7, start="glue5", en="fsm0.3")
c.glue(5, lambda load: load, "fsm0.2")
c.glue(3, lambda done, y, load: (done | y) & (1 ^ load), "cnt1", "glue3", "glue5")        # eight bits are out
c.glue(4, lambda go, y: y ^ go, "go1", "glue4")                                           # ATN is low
c.cross(3, "glue12")
c.glue(12, lambda go, y: y ^ go, "go2", "glue12")                                         # the chip holds the bus
c.glue(6, lambda v: v, "cross3")
c.shr(0, lsb_first=1, load="glue5", shift="glue10")
c.glue(10, lambda shift: shift, "fsm0.3")
c.glue(7, lambda bit, send: bit | (1 ^ send), "shr0", "fsm0.1")
c.glue(8, lambda clk, hold: 1 ^ (clk & hold), "fsm0.0", "glue6")
c.glue(9, lambda atn: 1 ^ atn, "glue4")
c.pin(0, out="glue7", oe=1, open_drain=1)   # DATA, which in0 hears
c.pin(1, out="glue8", oe=1, open_drain=1)   # CLK
c.pin(2, out="glue9", oe=1, open_drain=1)   # ATN
c = fit(c)

LISTEN, OPEN, UNLISTEN = 0x28, 0xF0, 0x3F
NAME = b"0:CHIP"
# kind (1 commands, 0 data), how many, the bytes
FILES = {"script": [1, 2, LISTEN, OPEN, 0, len(NAME), *NAME, 1, 1, UNLISTEN, 0xFF]}
RATE = 1_000_000
DECODE = "iec:data=0:clk=1:atn=2"
WANT = ["28", "L8", "F0", "O0", *[w for b in NAME for w in (f"{b:02X}", f"iec-1: {chr(b)}")], "EOI", "3F", "UNL"]
