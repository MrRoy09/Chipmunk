"""CAN sender that waits for a free bus and gives way, 1 Mbit/s, lane 0, for can_arb_tb.sv.
Pin0 goes to the TXD input of a CAN transceiver and pin1 comes from its RXD output: 0 is
dominant, 1 recessive. TXD needs a pull-up (most transceivers have one): the chip lets go
of pin0 before setup and after giving way.

It is can_config.py with two things added. For each frame, as there: write frame_length(),
queue frame_bytes(), then go0.

Waiting: after go the frame starts once the bus has been high for 11 bits, so it can be
given at any time. The frame is over 40 bits after TX FIFO 0 runs empty.

Giving way: a little past the middle of every bit it sends, the chip looks at the bus.
If it sent a 1 and the bus is 0, another sender has won: the chip lets go of the bus at
once, and one byte (of no meaning) appears in RX FIFO 0. The frame is not sent again by
itself: the host sees the byte, takes it out and queues the frame again.

Not here: it does not check for an acknowledge. It does not set its bit timing by the
other sender's edges while both send, as a CAN controller does: the bench passes with the
two clocks 1.2% apart and no transceiver delay, and a slow transceiver eats into that.
It needs all 6 CNTs and all 12 GLUEs of its half and the CRC, so the chip cannot be the
receiver of can_ack_config.py at the same time.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from can_config import frame_bits, frame_bytes, frame_length  # noqa: E402, F401
from chipmunk import Config  # noqa: E402

BIT = 60             # clocks
# The bus is free when it has been high this long without a break. 11 bits, less the 10
# clocks it takes the chip to hear the bus and to get its start bit out. Less again by the
# delay of a slow transceiver, there and back.
FREE = 11 * BIT - 10
# Look at the bus this many clocks after a bit goes out on pin0. The pin hears the bus 2
# clocks late, so 36 is 57% of the bit. Two senders that begin together can be a quarter
# bit apart, and a transceiver brings the bus back up to a quarter bit late: 57% is inside
# the same bit of both for any delay from 0 to 250 ns. Later for a slower transceiver.
SAMPLE = 36

ON, RUN_FREE, CRC, STROBE = 1, 2, 4, 8  # FSM outputs: 0 sending, 1 the run counter is free, 2 sending the CRC, 3 start
# Which unit does what; see can_ack_config.py. frame_length() must be told the length counter.
UNITS = dict(rx=1, tx=0, fsm=0, bit=0, length=2, byte=3, free=4, sample=5,
             real=0, wire=3, before=2, run=1, load=4, crc_now=5, drive=6, start=7, bad=8, lost=9, tell=10, low=11)


def add(c, u=UNITS):
    LEVEL = f"pin{u['rx']}.level"
    TICK, STUFF, LENGTH, BYTE, IS_FREE, LOOK = (
        f"cnt{n}" for n in (u["bit"], u["bit"] + 1, u["length"], u["byte"], u["free"], u["sample"]))
    REAL, WIRE, BEFORE, RUN, LOAD, CRC_NOW, DRIVE, START, BAD, LOST, TELL, LOW = (f"glue{u[k]}" for k in (
        "real", "wire", "before", "run", "load", "crc_now", "drive", "start", "bad", "lost", "tell", "low"))
    SENDING, FREE_RUN, IN_CRC, GO = (f"fsm{u['fsm']}.{k}" for k in range(4))
    # The first bit goes out 2 clocks after the start, not a whole bit later: in that
    # time another sender could have begun.
    c.cnt(u["bit"], period=BIT - 1, start_value=BIT - 2, start=START, en=1)           # bit time
    c.cnt(u["bit"] + 1, period=4, start=RUN, en=TICK)                                 # equal bits in a row
    c.cnt(u["length"], period=18, start_value=4, start=CRC_NOW, en=REAL)              # see can_config.frame_length
    c.cnt(u["byte"], period=7, start=START, en=REAL)                                  # 8 bits
    c.cnt(u["free"], period=FREE - 1, start=LOW, en=1)                                # how long the bus has been high
    c.cnt(u["sample"], period=BIT - 1, start_value=BIT - 4 - SAMPLE, start=START, en=1)  # where to look at each bit
    c.fsm(u["fsm"], ["go0", LENGTH, TICK, IS_FREE, LEVEL, "1"], {
        "idle":   ("go0", "wait", 0),
        # High for 11 bits, and still high in this very clock: if not, another sender has just
        # begun, and the chip waits for the end of its frame.
        "wait":   (IS_FREE, LEVEL, "strobe", "wait", 0),
        "strobe": ("1", "ready", STROBE),
        "ready":  ("1", "data", 0),      # the counters are set while nothing counts yet
        "data":   (LENGTH, "crc", ON | RUN_FREE),
        "crc":    (LENGTH, "tail", ON | RUN_FREE | CRC),
        "tail":   (TICK, "idle", RUN_FREE),
    })
    c.glue(u["real"], lambda tick, stuff, on: tick & (1 ^ stuff) & on, TICK, STUFF, SENDING)   # a real bit starts
    c.glue(u["wire"], lambda tick, stuff, d, y: ((1 ^ y) if stuff else d) if tick else y,
           TICK, STUFF, "crc", WIRE)                                                           # the wire
    c.glue(u["before"], lambda tick, wire, y: wire if tick else y, TICK, WIRE, BEFORE)         # the bit before
    c.glue(u["run"], lambda new, wire, before, free: new & (wire ^ before) | (1 ^ free),
           REAL, WIRE, BEFORE, FREE_RUN)                                                       # the run starts again
    c.glue(u["load"], lambda go, done, e: go | done & (1 ^ e), GO, BYTE, "txempty0")           # load
    c.glue(u["crc_now"], lambda done, crc: done & (1 ^ crc), LENGTH, IN_CRC)                   # now count the CRC
    c.glue(u["start"], lambda go: go, GO)                                                      # sets the counters
    # Holds the free counter at 0 while the bus is low. Counting from the last rising edge
    # and looking at the bus when the count is full is not enough: a rising edge in that very
    # clock, as at the end of an error flag, would pass for a free bus.
    c.glue(u["low"], lambda bus: 1 ^ bus, LEVEL)
    c.glue(u["bad"], lambda look, wire, bus, on: look & wire & (1 ^ bus) & on, LOOK, WIRE, LEVEL, SENDING)  # sent 1, heard 0
    c.glue(u["lost"], lambda bad, y, go: (bad | y) & (1 ^ go), BAD, LOST, GO)                  # until the next frame
    c.glue(u["tell"], lambda bad, lost: bad & (1 ^ lost), BAD, LOST)                           # once for a frame
    c.shr(0, load=LOAD, shift=REAL, din=1, push=TELL)
    c.crc(0x4599, 15, clear=GO, en=REAL, send=IN_CRC, din="shr0")
    # The wire GLUE starts at 0, which would be dominant: keep off the bus until it has gone
    # high. And let go of it for the rest of a frame that gave way.
    c.glue(u["drive"], lambda tick, y, lost: (tick | y) & (1 ^ lost), TICK, DRIVE, LOST)
    c.pin(u["tx"], out=WIRE, oe=DRIVE)


c = Config()
add(c)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
