"""CAN listener on pin4, 1 Mbit/s, lane 2, for can_listen_tb.sv and test.py.
Pin4 comes from the RXD output of a CAN transceiver: 0 is dominant, 1 recessive.

RX FIFO 2 gets every standard frame on the bus with the stuff bits taken out, as
5 bytes plus the data; parse() turns them back into a frame and checks the CRC. The
longest frame is 13 bytes and the FIFO holds 8, so read while a frame comes in.

It only listens: it never acknowledges, so another node has to. Frames with 29-bit
identifiers are stored but parse() does not know them. A frame broken off by an error
leaves too few bytes behind; when parse() finds nonsense, clear the FIFO and go on.

It never works out how long a frame is. Six equal bits cannot happen inside one, so
they end it: six 1s are the normal end, six 0s an error.

Everything is in half 1 of the chip, so can_config.py fits next to it: add(c).
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

BIT = 60     # clocks
SAMPLE = 43  # look at a bit this long after its start


def add(c):
    c.cnt(4, period=BIT - 1, start_value=BIT - SAMPLE, start="pin4.fall", en=1)  # bit time; every falling edge sets it right
    c.cnt(5, period=4, start="glue10", en="cnt4")        # equal bits in a row; ticks at the bit after 5 of them
    # Whole bytes. The 5 it starts from puts the data bytes on byte boundaries.
    c.cnt(6, period=7, start_value=5, start="glue12", en="glue8")
    # FSM outputs: 0 in a frame, 1 the run counter is free. It is held on a quiet bus, or a
    # start bit after five more 1s would be thrown away as a stuff bit.
    c.fsm(1, ["glue11", "pin4.level", "pin4.fall", "cnt4"], {
        "hunt":  ("glue11", "pin4.level", "idle", "hunt", 0b10),  # joining a busy bus, or after an error
        "idle":  ("pin4.fall", "start", 0b00),
        "start": ("cnt4", "pin4.level", "idle", "frame", 0b11),  # still low, or only a glitch?
        "frame": ("glue11", "pin4.level", "idle", "hunt", 0b11),
    })
    c.glue(8, lambda tick, stuff, on: tick & (1 ^ stuff) & on, "cnt4", "cnt5", "fsm1.0")  # a real bit: shift
    c.glue(14, lambda tick, wire, y: wire if tick else y, "cnt4", "pin4.level", "glue14")   # the bit before
    c.glue(10, lambda tick, wire, before, free: tick & (wire ^ before) | (1 ^ free),
           "cnt4", "pin4.level", "glue14", "fsm1.1")                                       # the run starts again
    c.glue(11, lambda sixth, wire, before: sixth & (1 ^ wire ^ before), "cnt5", "pin4.level", "glue14")  # six equal bits
    c.glue(12, lambda on: 1 ^ on, "fsm1.0")                                               # hold the byte counter
    c.glue(13, lambda done: done, "cnt6")                                                 # save
    c.shr(2, shift="glue8", din="pin4.level", push="glue13")


def parse(data):
    """The first frame in these bytes: (identifier, data, bytes used), with data None for a
    remote frame. None if there is no whole one yet. ValueError if it is damaged."""
    if len(data) < 3:
        return None
    ident = (data[0] & 3) << 9 | data[1] << 1 | data[2] >> 7
    if data[0] & 4 or data[2] & 0x20:
        raise ValueError("not a standard frame")
    remote = data[2] >> 6 & 1
    n = 0 if remote else min(data[2] & 15, 8)
    if len(data) < 5 + n:
        return None
    crc = 0
    for i in range(5, 8 * (5 + n) - 1):  # the start bit to the end of the CRC
        crc = (crc << 1 & 0x7FFF) ^ (0x4599 if (crc >> 14) ^ (data[i // 8] >> (7 - i % 8) & 1) else 0)
    if crc or not data[4 + n] & 1:
        raise ValueError("damaged frame")
    return ident, None if remote else bytes(data[3:3 + n]), 5 + n


c = Config()
add(c)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
