"""NEC infrared remote control in, from a receiver module such as the TSOP38238 on in0,
lane 0, for nec_listen_tb.sv. The module takes out the 38 kHz and pulls low while it sees light.

RX FIFO 0 gets 4 bytes for each key press, see parse(). While a key is held down remotes
send a short repeat code instead; that leaves no bytes.

After every flash comes a dark time, 0.56 ms for a 0 and 1.69 ms for a 1, so look 0.9 ms
after the light goes off (later, and a fast remote's next bit could come first). 3 ms without a new flash happens only in the 9 ms flash and the
pause that begin a message: that restarts the byte counter.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402



def parse(data):
    """(address, command), or ValueError. Newer remotes use both address bytes: 16 bits."""
    if len(data) != 4 or data[2] ^ data[3] != 255:
        raise ValueError("damaged message")
    return (data[0] if data[0] ^ data[1] == 255 else data[0] | data[1] << 8), data[2]


assert parse([4, 251, 8, 247]) == (4, 8) and parse([0x34, 0x12, 1, 254]) == (0x1234, 1)

c = Config()
c.cnt(0, period=53999, start="in0.rise", en=1)                        # 0.9 ms after a flash
c.cnt(1, period=7, start="glue3", en="glue1")                         # 8 bits
c.cnt(2, period=59999, start="in0.fall", en=1)                        # 1 ms
c.cnt(3, period=2, start="in0.fall", en="cnt2")                       # 3 ms without a new flash
c.glue(4, lambda rise, y, tick: rise | y & (1 ^ tick), "in0.rise", "glue4", "cnt0")  # look once per flash
c.glue(1, lambda tick, y: tick & y, "cnt0", "glue4")                  # shift
c.glue(2, lambda done: done, "cnt1")                                  # save
c.glue(3, lambda quiet: quiet, "cnt3")                                # a new message
c.shr(0, lsb_first=1, shift="glue1", din="in0.level", push="glue2")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
