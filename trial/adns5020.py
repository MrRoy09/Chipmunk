"""ADNS-5020 mouse sensor, one data wire, mode 3: the chip resets it and reads its number and a movement.

125 kHz, so that the 4 us the sensor wants between address and data pass in half a clock. The
chip only pulls the data wire low; a resistor makes the 1s, and the sensor talks while the chip sends 1s.
"""
from spi_script import *  # noqa: F403

c, FLAGS = setup(half=250, mode=3, sdio=1)
FILES = script(send(0x3A | 0x80, 0x5A), wait(100), send(0x00, 0xFF, back=[0x12]), wait(10), send(0x02, 0xFF, back=[0x80]), wait(10),
               send(0x03, 0xFF, back=[0x15]), wait(10), send(0x04, 0xFF, back=[0xF3]))
RATE = 6_000_000
DECODE, MORE = decode("adns5020", 3), ["-A", "adns5020"]
WANT = ["Chip_Reset: 0x5a", "Product_ID: 18", "Motion: 128", "Delta_X: 21", "Delta_Y: 243"]
