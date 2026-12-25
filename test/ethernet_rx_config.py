"""10BASE-T Ethernet in, lane 0, for ethernet_rx_tb.sv. IN 0 hears RD-, the inverse of the
line, from a line receiver. test/ethernet_config.py sends.

A bit lasts 6 clocks and has an edge in its middle. Each such edge starts a wait of 4 clocks.
By then the wire shows the first half of the next bit, which on RD- is the bit itself, and the
SHR takes it. An edge during the wait is one between two bits and is passed over. So the
receiver follows the sender bit by bit and their clocks need not agree.

The comparator finds the start of the frame (D5). From there every 8 bits are a byte for the
RX FIFO, addresses first and checksum last, until the wire has been still for 2 bits. Link
pulses move the SHR but never look like a start.

Bytes come at 1.25 million a second and the FIFO holds 8. So ask "is a byte waiting?" over and
over (any command byte answers that), and as soon as one is, read in one message with an SPI
clock of 10 MHz, taking MISO on the falling edge. After the frame the chip sends zeros:
body() finds the end from the checksum.
"""
import pathlib
import sys
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

def body(data):
    """The frame at the start of what was read, without its checksum: the shortest run of at
    least 64 bytes whose checksum fits. None if there is none."""
    data = bytes(data)
    crc = zlib.crc32(data[:60])
    for n in range(64, len(data) + 1):
        if crc == int.from_bytes(data[n - 4:n], "little"):
            return data[:n - 4]
        crc = zlib.crc32(data[n - 4:n - 3], crc)


c = Config()
c.glue(0, lambda rise, fall, wait: (rise | fall) & (1 ^ wait), "in0.rise", "in0.fall", "glue1")  # an edge in the middle of a bit
c.glue(1, lambda edge, y, tick: edge | y & (1 ^ tick), "glue0", "glue1", "cnt0")       # the wait
c.cnt(0, period=2, start="glue0", en="glue1")                                          # ends 4 clocks after the edge
c.cnt(2, period=11, start="glue0", en=1)                                               # still for 2 bits
c.glue(2, lambda start, y, still: (start | y) & (1 ^ still), "match0", "glue2", "cnt2")  # in a frame
c.glue(3, lambda tick, frame: tick & frame, "cnt0", "glue2")                           # a bit of the frame
c.cnt(3, period=7, start="cnt2", en="glue3")                                           # 8 bits
c.shr(0, lsb_first=1, shift="cnt0", din="in0.level", push="cnt3", match=0xD5)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
