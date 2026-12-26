"""MAX7219, 8 digits of LEDs on SPI: the chip sets it up and writes digits."""
from spi_script import *  # noqa: F403

c, FLAGS = setup()
FILES = script(send(0x0F, 0), send(0x0C, 1), send(0x0B, 7), send(0x0A, 8), send(0x09, 0x0F), send(1, 0x07), send(8, 0x7E))
DECODE, MORE = decode("max7219"), ["-A", "max7219"]
WANT = ["Display test: off", "Shutdown: off", "Scan limit: 8", "Intensity: 8", "Decode: 0b00001111", "Digit 1: 07", "Digit 8: 7E"]
