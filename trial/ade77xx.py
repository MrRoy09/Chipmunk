"""ADE7758 energy meter on SPI, mode 1: the chip writes and reads registers of one, two and three bytes."""
from spi_script import *  # noqa: F403

c, FLAGS = setup(half=6, mode=1)
FILES = script(send(0x13 | 0x80, 0x44), send(0x13, 0xFF, back=[0x44]), send(0x1C | 0x80, 0x01, 0x90), send(0x01, 0xFF, 0xFF, back=[0xBE, 0xEF]),
               send(0x0A, 0xFF, 0xFF, 0xFF, back=[0x12, 0x34, 0x56]))
DECODE, MORE = decode("ade77xx", 1), ["-A", "ade77xx"]
WANT = ["OPMODE: 0x44", "OPMODE: 0x44", "LINECYC: 0x190", "AWATTHR: 0xbeef", "AIRMS: 0x123456"]
