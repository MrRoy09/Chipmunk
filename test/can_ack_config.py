"""CAN receiver that acknowledges, 1 Mbit/s, lane 0, for can_ack_tb.sv.
Pin1 comes from the RXD output of a CAN transceiver and pin0 goes to its TXD input: 0 is
dominant, 1 recessive. Pin0 only ever pulls low, so TXD needs a pull-up (most transceivers
have one).

Like can_listen_config.py, RX FIFO 0 gets every standard frame with the stuff bits taken
out, as 5 bytes plus the data, and can_listen_config.parse() reads them. New here: the chip
finds the end of the frame by itself, checks the CRC, and if it is right pulls the bus low
for the one acknowledge bit. So it can be the only other node on a bus.

How it finds the end: the FSM reads the length field bit by bit as it arrives and branches
on each bit, to a row that waits for that many bytes. A frame of 5 bytes enters the chain
of byte rows at "5 left". That takes 40 states; the FSMs before the memory blocks had 16.

Not acknowledged: frames with a 29-bit identifier (stored, as before), and anything with
a wrong CRC or broken off by an error. It never sends an error flag.

After six equal bits inside a frame, `dead` makes the FSM run through its remaining rows
at one row a clock and end without an acknowledge, so that it is back in time for the
next frame. Everything is in block 0, where the CRC listens.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

BIT = 60     # clocks
SAMPLE = 43  # look at a bit this long after its start
# The acknowledge starts at a bit's edge, not where it is sampled. The edge counter ticks EDGE clocks
# after each sample, which puts the pull on the bus about one clock after the edge (the pin
# hears the bus 2 clocks late and drives 2 clocks after the tick). Tune it here.
EDGE = 17

ON, FREE, PULL = 1, 2, 8  # FSM outputs: 0 in a frame, 1 the run counter is free, 3 pull the bus low
# Which unit does what. The numbers are free within block 0, except that the run counter is
# the odd partner of the bit timer; these are ones where no GLUE or FSM input is fought over.
UNITS = dict(rx=1, tx=0, fsm=0, bit=4, byte=2, edge=0,
             real=0, before=10, run=11, six=4, between=5, dead=3, good=6, sampled=1, save=9)


def add(c, u=UNITS):
    LEVEL, FALL = f"pin{u['rx']}.level", f"pin{u['rx']}.fall"
    TICK, STUFF, BYTE, AT_EDGE = f"cnt{u['bit']}", f"cnt{u['bit'] + 1}", f"cnt{u['byte']}", f"cnt{u['edge']}"
    REAL, BEFORE, RUN, SIX, BETWEEN, DEAD, GOOD, SAMPLED, SAVE = (
        f"glue{u[k]}" for k in ("real", "before", "run", "six", "between", "dead", "good", "sampled", "save"))
    IN_FRAME, RUN_FREE, PULLING = (f"fsm{u['fsm']}.{k}" for k in (0, 1, 3))
    c.cnt(u["bit"], period=BIT - 1, start_value=BIT - SAMPLE, start=FALL, en=1)  # bit time; every falling edge sets it right
    c.cnt(u["bit"] + 1, period=4, start=RUN, en=TICK)      # equal bits in a row; ticks at the bit after 5 of them
    # Whole bytes. The 5 it starts from puts the end of the length field, and then of every
    # data byte, on a byte boundary. It counts real bits, like the SHR.
    c.cnt(u["byte"], period=7, start_value=5, start=BETWEEN, en=REAL)
    c.cnt(u["edge"], period=BIT - 1, start_value=BIT + 1 - EDGE, start=SAMPLED, en=1)  # the bit's edge
    frame = ON | FREE
    rows = {
        "hunt":    (SIX, LEVEL, "idle", "hunt", FREE),       # joining a busy bus, and after every frame
        "idle":    (FALL, "start", 0),
        # The start bit: still low, or only a glitch? The run counter is held here, so the start
        # bit is the first bit of its run whatever "the bit before" says. (The bit timer runs on
        # between frames, and a tick of it in the very clock the falling edge arrives has
        # already taken the 0 as the bit before.)
        "start":   (REAL, LEVEL, "idle", "id a", ON),
        "id a":    (BYTE, "id b", frame),                    # identifier bits 1 and 2
        "id b":    (BYTE, "id c", frame),                    # 8 more
        "id c":    (REAL, "remote?", frame),                 # the 11th
        "remote?": (REAL, LEVEL, "remote", "long?", frame),  # a remote frame has a length but no data
        "long?":   (REAL, LEVEL, "long", "r0", frame),       # a 29-bit identifier follows
        "r0":      (REAL, "len 8?", frame),
        # The length, top bit first. 8 to 15 all mean 8 bytes.
        "len 8?":  (REAL, LEVEL, "len 8", "len 4?", frame),
        "len 8":   (BYTE, "8 left", frame),                  # its other three bits do not matter
        "len 4?":  (REAL, LEVEL, "4-7", "0-3", frame),
        "0-3":     (REAL, LEVEL, "2-3", "0-1", frame),
        "0-1":     (REAL, LEVEL, "1 left", "crc a", frame),
        "2-3":     (REAL, LEVEL, "3 left", "2 left", frame),
        "4-7":     (REAL, LEVEL, "6-7", "4-5", frame),
        "4-5":     (REAL, LEVEL, "5 left", "4 left", frame),
        "6-7":     (REAL, LEVEL, "7 left", "6 left", frame),
        "remote":  (BYTE, "crc a", frame),                   # skip the length
    }
    for n in range(8, 0, -1):
        rows[f"{n} left"] = (BYTE, f"{n - 1} left" if n > 1 else "crc a", frame)
    rows["crc a"] = (BYTE, "crc b", frame)                   # 8 of the 15 CRC bits
    for a, b in zip("bcdefgh", "cdefghi"):
        rows[f"crc {a}"] = (REAL, f"crc {b}" if b != "i" else "delimiter", frame)
    rows |= {
        # The next real bit is the CRC delimiter (a stuff bit before it is skipped like any
        # other). The CRC register is 0 now if nothing was damaged, and the delimiter must be 1.
        "delimiter": (REAL, LEVEL, "good?", "hunt", frame),
        "good?":     ("1", GOOD, "edge", "hunt", frame),
        "edge":      (AT_EDGE, "ack", FREE),                 # the acknowledge bit begins
        "ack":       (AT_EDGE, "hunt", FREE | PULL),         # and ends
        "long":      (SIX, LEVEL, "idle", "hunt", frame),    # stored until six equal bits end it
    }
    # All 8 inputs. The 1 is for the row good? and for the jump rows.
    c.fsm(u["fsm"], [REAL, BYTE, LEVEL, AT_EDGE, GOOD, FALL, SIX, "1"], rows)
    # A real bit: a sample that is not a stuff bit. Once dead it stays 1, which hurries the FSM along.
    c.glue(u["real"], lambda tick, stuff, on, dead: dead | tick & (1 ^ stuff) & on, TICK, STUFF, IN_FRAME, DEAD)
    c.glue(u["before"], lambda tick, wire, y: wire if tick else y, TICK, LEVEL, BEFORE)          # the bit before
    c.glue(u["run"], lambda tick, wire, before, free: tick & (wire ^ before) | (1 ^ free),
           TICK, LEVEL, BEFORE, RUN_FREE)                                                        # the run starts again
    c.glue(u["six"], lambda sixth, wire, before: sixth & (1 ^ wire ^ before), STUFF, LEVEL, BEFORE)  # six equal bits
    c.glue(u["between"], lambda on: 1 ^ on, IN_FRAME)                                            # between frames
    c.glue(u["dead"], lambda six, on, dead, free: (six & on | dead) & free, SIX, IN_FRAME, DEAD, RUN_FREE)  # until idle
    c.glue(u["good"], lambda zero, dead: zero & (1 ^ dead), "crczero", DEAD)                     # the CRC came out right
    # Sets the edge counter right at every sample, but not while pulling: the pull then lasts
    # exactly one bit, however late the chip hears its own falling edge through a transceiver.
    c.glue(u["sampled"], lambda tick, pulling: tick & (1 ^ pulling), TICK, PULLING)
    c.glue(u["save"], lambda done, dead: done & (1 ^ dead), BYTE, DEAD)
    c.shr(0, shift=REAL, din=LEVEL, push=SAVE)
    c.crc(0x4599, 15, clear=BETWEEN, en=REAL, din=LEVEL)
    c.pin(u["tx"], out="0", oe=PULLING)


c = Config()
add(c)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
