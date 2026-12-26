"""ST7735 colour display on SPI with a data/command wire (the level on out0): a window of 2 by 2, four pixels, display on.

The decoder names a command when the next one begins, so a NOP ends the run.
"""
from spi_script import *  # noqa: F403

c, FLAGS = setup()


def command(code, *data):
    return send(code) + (TURN + send(*data) + TURN if data else [])


PIXELS = [0xF8, 0x00, 0x07, 0xE0, 0x00, 0x1F, 0xFF, 0xFF]
FILES = script(command(0x3A, 0x05), command(0x2A, 0, 2, 0, 3), command(0x2B, 0, 1, 0, 2), command(0x2C, *PIXELS), command(0x29), command(0x00))
DECODE, MORE = "st7735:cs=2:clk=0:mosi=1:dc=4", ["-A", "st7735=command:data:description"]
WANT = ["3A", "05", "2A", "COLMOD: Interface pixel format", "00", "02", "00", "03", "2B", "CASET: Column address set", "00", "01", "00", "02",
        "2C", "RASET: Row address set", *[f": {b:02X}" for b in PIXELS], "29", "RAMWR: Memory write", "00", "DISPON: Display on"]
