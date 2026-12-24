"""I2C to SPI converter, for i2c_spi_tb.sv: an SPI chip on an I2C bus. No host once it is set up.

  I2C target 0x42 (SCL pin1, SDA pin2, up to 400 kHz), block 0
  SPI controller, mode 0, 10 MHz (SCK out3, MOSI out4, MISO in2, CS pin3), block 1

An I2C write becomes one SPI transfer: CS falls when the address was ours, the bytes go out as
they come, and CS rises at the stop or repeated start. What the SPI chip answered meanwhile is
kept, and I2C reads fetch it: read as many bytes as were written, 16 at most, or the rest comes
with the next read. That is how the I2C to SPI chips on the market work too.

The bytes cross between the blocks over FIFO links, and three CROSS wires carry the state of
the I2C transfer, which bytes alone do not show.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
import bridge_config  # noqa: E402
import i2c_target_config  # noqa: E402
from chipmunk import Config  # noqa: E402
from place import move  # noqa: E402


def converter(address):
    c = Config()
    move(c, i2c_target_config.target(address, link=2), 0)
    c.cross(0, "glue0")   # past the address, with short gaps
    c.cross(1, "glue1")   # it is a read
    c.cross(2, "glue10")  # start or stop
    spi = Config()
    bridge_config.spi(spi, link=0, own_cs=False)
    move(c, spi, 1, pin0="out3", pin1="out4", in1="in2")
    c.glue(14, lambda ours, read: ours & (1 ^ read), "cross0", "cross1")  # a write to us
    c.glue(17, lambda edge: edge, "cross2")
    c.fsm(2, ["glue14", "glue17", "1"], {
        # Right after the chip starts, GLUE 0 is 1 for a moment: wait for a real start first.
        "new":  ("glue17", "idle", 0),
        "idle": ("glue14", "on", 0),
        "on":   ("glue17", "off", 1),
        "off":  ("1", "glue14", "off", "idle", 0),  # block 0 takes a few clocks to see its own stop
    })
    c.glue(20, lambda on, busy: 1 ^ (on | busy), "fsm2.0", "glue22")      # CS; busy matters if SCK is made slower
    c.pin(3, out="glue20", oe=1, idle_high=1)
    return c


c = converter(0x42)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
