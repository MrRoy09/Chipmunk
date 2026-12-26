"""An SD card in SPI mode: the chip starts it, reads a block of 512 bytes.

Only a read: the decoder shows a write as well, but not both in one record. After a read it shows
the read's bytes again for the write, and after a write it takes every block for a write.
"""
from spi_script import *  # noqa: F403

c, FLAGS = setup(half=75)  # 400 kHz, the most a card takes while it starts


def crc7(data):
    r = 0
    for b in data:
        for i in range(7, -1, -1):
            r = r << 1 & 0x7F ^ (9 if (r >> 6) ^ (b >> i & 1) else 0)
    return r << 1 | 1


def crc16(data):
    r = 0
    for b in data:
        for i in range(7, -1, -1):
            r = r << 1 & 0xFFFF ^ (0x1021 if (r >> 15) ^ (b >> i & 1) else 0)
    return list(r.to_bytes(2, "big"))


def command(n, arg=0, answer=0, out=(), back=()):
    """The command, a byte of waiting, R1; then out to the card or back from it; then 8 clocks."""
    token = [0x40 | n, *arg.to_bytes(4, "big")]
    sent = [*token, crc7(token), 0xFF, 0xFF, *(out or [0xFF] * len(back)), 0xFF]
    return send(*sent, back=[answer, *(back or [0xFF] * len(out)), 0xFF])


assert crc7([0x40, 0, 0, 0, 0]) == 0x95 and crc16([0xFF] * 512) == [0x7F, 0xA1]  # the standard's own values
THERE = [n * 5 + 1 & 0xFF for n in range(512)]
FILES = script(command(0, answer=1), command(55, answer=1), command(41, 0x40000000, answer=0), command(16, 512),
               command(17, 0x1200, back=[0xFF, 0xFE, *THERE, *crc16(THERE)]))
RATE = 6_000_000
DECODE, MORE = decode("sdcard_spi"), ["-A", "sdcard_spi"]
WANT = ["Reset the SD card", "R1: 0x01", "Card is in idle state", "Next command is an application-specific command", "R1: 0x01",
        "Send HCS info and activate the card init process", "R1: 0x00", "Card is not in idle state", "Set the block length to 512 bytes", "R1: 0x00",
        "Read a block from address 0x1200", "R1: 0x00", "Start Block", f"Block data: {THERE}", "CRC"]
ALLOW = ["sdcard_spi-1: No error in the sequence of erase commands"]
