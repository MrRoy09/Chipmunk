"""CAN data frames out on pin0, 1 Mbit/s, for can_tb.sv and test.py. Lane 0.
Pin0 goes to the TXD input of a CAN transceiver: 0 is dominant, 1 recessive. It needs
a pull-up (most transceivers have one) for the time before setup.

For each frame: write frame_length(), queue frame_bytes(), then go0. A frame longer
than 8 bytes needs the rest pushed in time (a byte lasts at least 8 us). Then leave
the bus alone for 11 bits after the CRC (delimiter, acknowledge, end of frame) and
3 more before the next frame.

It only sends. It does not check for an acknowledge, wait for a free bus or give way
to another sender, so use it where nobody else starts frames.

  data  the start bit up to the last data bit
  crc   the 15 checksum bits
  tail  one more place, because CAN also stuffs after a CRC that ends in 5 equal bits
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config, address  # noqa: E402

BIT = 60  # clocks


def frame_bits(ident, data):
    """Standard frame: start, 11-bit identifier, RTR, IDE and r0 all 0, length, data."""
    if not 0 <= ident < 2048 or len(data) > 8:
        raise ValueError("a standard frame has an 11-bit identifier and up to 8 bytes")
    return f"0{ident:011b}000{len(data):04b}" + "".join(f"{b:08b}" for b in data)


def frame_bytes(ident, data):
    bits = frame_bits(ident, data)
    bits += "1" * (-len(bits) % 8)  # never sent
    return [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]


def frame_length(count, cnt=2):
    """Register writes for a frame with count data bytes. CNT 2 (or cnt, if placed) counts the frame's bits
    up to the CRC, then restarts 15 short of its period for the CRC itself."""
    last = 19 + 8 * count - 1
    a = address("cnt", cnt)
    return [(a, last & 0xFF), (a + 1, last >> 8), (a + 2, last - 14), (a + 3, 0)]


c = Config()
c.cnt(0, period=BIT - 1, start="go0", en=1)                # bit time
c.cnt(1, period=4, start="glue3", en="cnt0")               # equal bits in a row; ticks where a stuff bit goes
c.cnt(2, period=18, start_value=4, start="glue5", en="glue0")  # see frame_length
c.cnt(3, period=7, start="go0", en="glue0")                # 8 bits
# FSM outputs: 0 sending, 1 the run counter is free, 2 sending the CRC
c.fsm(0, ["go0", "cnt2", "cnt0"], {
    "idle": ("go0", "data", 0b000),
    "data": ("cnt2", "crc", 0b011),
    "crc":  ("cnt2", "tail", 0b111),
    "tail": ("cnt0", "idle", 0b010),
})
c.glue(0, lambda tick, stuff, on: tick & (1 ^ stuff) & on, "cnt0", "cnt1", "fsm0.0")   # a real bit starts
c.glue(7, lambda tick, stuff, d, y: ((1 ^ y) if stuff else d) if tick else y,
       "cnt0", "cnt1", "crc", "glue7")                                                 # the wire
c.glue(2, lambda tick, wire, y: wire if tick else y, "cnt0", "glue7", "glue2")         # the bit before
c.glue(3, lambda new, wire, before, free: new & (wire ^ before) | (1 ^ free),
       "glue0", "glue7", "glue2", "fsm0.1")                                            # the run starts again
c.glue(4, lambda go, done, e: go | done & (1 ^ e), "go0", "cnt3", "txempty0")          # load
c.glue(5, lambda done, crc: done & (1 ^ crc), "cnt2", "fsm0.2")                        # now count the CRC
c.shr(0, load="glue4", shift="glue0", din=1)
c.crc(0x4599, 15, clear="go0", en="glue0", send="fsm0.2", din="shr0")
# The wire GLUE starts at 0, which would be dominant: keep off the bus until it has gone high.
c.glue(6, lambda tick, y: tick | y, "cnt0", "glue6")
c.pin(0, out="glue7", oe="glue6")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
