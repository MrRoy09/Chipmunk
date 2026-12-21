"""I2S audio out, 16-bit stereo, lane 0, for i2s_tb.sv.
Pins: 0 SCK (1.5 MHz, so 46.9 kHz stereo), 1 SD, 2 WS (low = left).

Queue left high, left low, right high, right low for each sample, then go0. It is
the SPI controller plus one CNT and one GLUE for WS. An empty FIFO ends the stream.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

c = Config()
c.cnt(0, period=19, start="go0", en="glue2")  # half an SCK period
c.cnt(1, period=7, start="go0", en="glue1")   # 8 bits
c.glue(0, lambda tick, sck: sck ^ tick, "cnt0", "glue0")                                             # SCK
c.glue(1, lambda tick, sck: tick & sck, "cnt0", "glue0")                                             # shift
c.glue(2, lambda b, go, done, e: (b | go) & (1 ^ (done & e)), "glue2", "go0", "cnt1", "txempty0")    # busy
c.glue(3, lambda go, done, e: go | done & (1 ^ e), "go0", "cnt1", "txempty0")                        # load
c.cnt(2, period=15, start_value=1, start="go0", en="glue1")  # 16 bits, one early: WS leads the data by a bit
c.glue(4, lambda tick, ws, go: (ws ^ tick) & (1 ^ go), "cnt2", "glue4", "go0")                       # WS
c.shr(0, load="glue3", shift="glue1")
c.pin(0, out="glue0", oe=1)
c.pin(1, out="shr0", oe=1)
c.pin(2, out="glue4", oe=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
