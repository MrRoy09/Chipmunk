"""SSI32, messages between two chips on SPI: both send at once, then both acknowledge."""
from spi_script import *  # noqa: F403

c, FLAGS = setup()
FILES = script(send(0x01, 0x02, 3, 0x5C, 0xA1, 0xA2, 0xA3, *[0] * 9, back=[0x04, 0x00, 2, 0x77, 0xB1, 0xB2, *[0] * 10]),
               send(0x80, 0, 0, 0, back=[0x81, 0, 0, 0]))
DECODE, MORE = decode("ssi32", options=":msgsize=16"), ["-A", "ssi32"]
WANT = ["> CTRL:0x01, LUN:0x02, SIZE:0x03, CRC:0x5c, DATA:0xa1a2a3", "< CTRL:0x04, LUN:0x00, SIZE:0x02, CRC:0x77, DATA:0xb1b2", "> ACK:0x80", "< ACK:0x81"]
