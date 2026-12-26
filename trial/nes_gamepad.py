"""A Nintendo gamepad: the chip is the console. The chip select is the pad's latch: high at rest, when the
pad's shift register follows the buttons, low while the clock takes them out. 83 kHz, as the console's."""
from spi_script import *  # noqa: F403

c, FLAGS = setup(half=360, mode=2)
UP, A, START = 0x08, 0x80, 0x10
FILES = script(send(0xFF, back=[0xFF]), wait(100), send(0xFF, back=[0xFF ^ A]), wait(100), send(0xFF, back=[0xFF ^ A ^ UP ^ START]))
RATE = 6_000_000
DECODE, MORE = decode("nes_gamepad", 2), ["-A", "nes_gamepad"]
WANT = ["No button is pressed", ": A\n", "A + Start + North"]
