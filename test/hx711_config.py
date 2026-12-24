"""HX711 load cell amplifier for scales, clock pin0, data pin1, lane 0, for hx711_tb.sv.

go0 asks for one reading. It waits until the HX711 is ready (10 or 80 times a second) and
then RX FIFO 0 gets 3 bytes for parse(). The number of clock pulses chooses the next input:
25 for A with gain 128, 26 for B with gain 32, 27 for A with gain 64.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

PULSES = 25


def parse(data):
    return int.from_bytes(bytes(data), "big", signed=True)


assert parse([0xFF, 0xFF, 0xFE]) == -2

c = Config()
c.cnt(0, period=59, start="glue7", en="glue2")                       # 1 us, half a clock pulse
c.cnt(1, period=PULSES - 1, start="glue7", en="glue4")
c.cnt(2, period=7, start="glue7", en="glue4")                        # 8 bits
c.glue(6, lambda go, y, begin: go | y & (1 ^ begin), "go0", "glue6", "glue7")             # a reading is wanted
c.glue(7, lambda want, wait, busy, y: want & (1 ^ wait) & (1 ^ busy) & (1 ^ y),
       "glue6", "pin1.level", "glue2", "glue7")                                           # begin
c.glue(2, lambda begin, y, done: begin | y & (1 ^ done), "glue7", "glue2", "cnt1")        # busy
c.glue(3, lambda tick, sck: sck ^ tick, "cnt0", "glue3")                                  # the clock
c.glue(4, lambda tick, sck: tick & sck, "cnt0", "glue3")                                  # shift
c.glue(5, lambda done: done, "cnt2")                                                      # save
c.shr(0, shift="glue4", din="pin1.level", push="glue5")
c.pin(0, out="glue3", oe=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
