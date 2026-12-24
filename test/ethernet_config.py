"""10BASE-T Ethernet out, lane 0, for ethernet_tb.sv. TD+ pin0, TD- pin1, through a line
driver and the usual transformer.

Queue the first 8 bytes of frame(), go0, and push the rest in one message with an SPI clock of
10 MHz: slower and the FIFO runs dry before the end, faster and it overflows.
For a full frame both clocks have to agree to about 0.05%, which crystals do easily. Leave 9.6 us between frames. The link pulses that say
"I am here" every 16 ms come by themselves. It only sends.
"""
import zlib
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402



def frame(target, source, kind, data):
    """Preamble, addresses, type, data (filled up to 46 bytes) and checksum."""
    body = bytes(target) + bytes(source) + kind.to_bytes(2, "big") + bytes(data).ljust(46, b"\0")
    return [0x55] * 7 + [0xD5, *body, *zlib.crc32(body).to_bytes(4, "little")]


c = Config()
c.cnt(0, period=2, start="go0", en="glue3")                    # half a bit, 50 ns
c.cnt(1, period=15, start="go0", en="cnt0")                    # 8 bits
c.cnt(2, period=16, start="glue5", en=1)                       # the high end of a frame, 300 ns
c.cnt(4, period=59999, en=1)                                   # 1 ms
c.cnt(5, period=15, en="cnt4")                                 # 16 ms
c.cnt(3, period=5, en="glue2")                                # a link pulse, 100 ns
c.glue(0, lambda tick, y: y ^ tick, "cnt0", "glue0")           # second half of the bit
c.glue(1, lambda tick, half: tick & half, "cnt0", "glue0")     # shift
c.glue(3, lambda y, go, done, e: go | y & (1 ^ (done & e)), "glue3", "go0", "cnt1", "txempty0")  # busy
c.glue(10, lambda go, done, e: go | done & (1 ^ e), "go0", "cnt1", "txempty0")                    # load
c.glue(4, lambda half: half, "glue0")                          # in step with the SHR
c.glue(5, lambda busy: busy, "glue3")                          # in step with the SHR
c.glue(6, lambda d, half: 1 ^ d ^ half, "shr0", "glue4")       # a 1 is low, then high
c.glue(7, lambda on, y, end: on | y & (1 ^ end), "glue5", "glue7", "cnt2")                # frame or its end
c.glue(8, lambda on: on, "glue5")
c.glue(9, lambda on, wire, end, pulse: wire if on else end | pulse, "glue8", "glue6", "glue7", "glue2")  # TD+
c.glue(2, lambda start, y, end: start | y & (1 ^ end), "cnt5", "glue2", "cnt3")                # link pulse
c.glue(11, lambda on, wire: on & (1 ^ wire), "glue8", "glue6")                                   # TD-
c.shr(0, lsb_first=1, load="glue10", shift="glue1")
c.pin(0, out="glue9", oe=1)
c.pin(1, out="glue11", oe=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
