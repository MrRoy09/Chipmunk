"""A 2 Mbyte SPI flash (MX25L1605D): the chip reads its ID, erases a sector, waits, writes a page and reads it, plain and fast."""
from spi_script import *  # noqa: F403

c, FLAGS = setup()
TEXT = b"chipmunk"
FILES = script(send(0x9F, 0xFF, 0xFF, 0xFF, back=[0xC2, 0x20, 0x15]), send(0x06), send(0x20, 0x01, 0x20, 0x00), send(0x05, 0xFF, back=[0x03]),
               send(0x05, 0xFF, back=[0x00]), send(0x06), send(0x02, 0x01, 0x20, 0x00, *TEXT), send(0x05, 0xFF, back=[0x00]),
               send(0x03, 0x01, 0x20, 0x00, *[0xFF] * 8, back=TEXT), send(0x0B, 0x01, 0x20, 0x00, 0, *[0xFF] * 8, back=TEXT))
DECODE, MORE = decode("spiflash", options=":chip=macronix_mx25l1605d"), ["-A", "spiflash"]
HEX = TEXT.hex(" ")
WANT = ["Manufacturer ID: 0xc2", "Memory type: 0x20", "Device ID: 0x15", "Write enable", "Erase sector", "0x012000", "Page program (addr 0x012000, 8 bytes): " + HEX,
        "Read data (addr 0x012000, 8 bytes): " + HEX, "Fast read data (addr 0x012000, 8 bytes): " + HEX]
