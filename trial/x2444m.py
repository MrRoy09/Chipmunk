"""X2444, a small memory with a chip select that is high, on SPI: recall, write enable, a write, a read, a store."""
from spi_script import *  # noqa: F403

c, FLAGS = setup(half=40, cs_high=1)  # 750 kHz, the part takes 1 MHz
FILES = script(send(0x85), wait(5), send(0x84), send(0x83 | 5 << 3, 0xCA, 0xFE), send(0x86 | 5 << 3, 0xFF, 0xFF, back=[0xCA, 0xFE]), send(0x81))
DECODE, MORE = decode("x2444m", more=":cs_polarity=active-high"), ["-A", "x2444m"]
WANT = ["RCL", "WREN", "WRITE: 0x5 => 0xcafe", "READ: 0x5 => 0xcafe", "STO"]
