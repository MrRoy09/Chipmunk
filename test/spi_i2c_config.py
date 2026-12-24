"""SPI to I2C converter, for spi_i2c_tb.sv: an I2C bus for someone who only speaks SPI.
No host once it is set up.

  SPI target, mode 0, up to 4 MHz (SCK pin0, MOSI pin1, MISO pin2, CS in0), block 0
  I2C controller, 380 kHz (SCL pin4, SDA pin5), block 1

An SPI transfer with in1 low is one I2C transfer, sent when CS rises: the address byte, then the
data, or 0xFF for every byte wanted in a read. 16 bytes at most. out3 is high until it is done.
Every byte that was on the I2C bus, the address first, then waits for an SPI transfer
with in1 high, whose own bytes are thrown away. Fetch them all before the next transfer.
If the I2C chip refused a byte, that was the last one, and 0xFF comes after it.

FIFO links carry the bytes and a CROSS wire says that CS rose, which bytes alone do not show.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
import fabric_config  # noqa: E402
import spi_target_config  # noqa: E402
from chipmunk import Config  # noqa: E402
from place import move  # noqa: E402

c = Config()
move(c, spi_target_config.target(link=2, save=(lambda done, fetch: done & (1 ^ fetch), "cnt1", "in1.level")), 0)
c.glue(5, lambda rise: rise, "in0.rise")
c.cross(0, "glue5")
c.glue(18, lambda rise, empty: rise & (1 ^ empty), "cross0", "txempty2")            # begin, if there is something to send
fabric_config.i2c(c, go="glue18", load="glue21", link=0)
c.glue(20, lambda go, sda, scl: go | 1 ^ (sda & scl), "glue18", "fsm2.0", "fsm2.2")  # busy: only at rest both levels are 1
# If the I2C chip refuses a byte the rest is still queued: throw it away, or it would go out
# in front of the next transfer. FSM outputs: 0 not done yet, 1 take a byte out.
c.fsm(3, ["glue18", "glue20", "txempty2", "1"], {
    "rest":    ("glue18", "sending", 0b00),
    "sending": ("1", "glue20", "sending", "look", 0b01),
    "look":    ("1", "txempty2", "rest", "drop", 0b01),
    "drop":    ("1", "look", 0b11),
})
c.glue(21, lambda load, drop: load | drop, "glue16", "fsm3.1")
c.out(3, "fsm3.0")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
