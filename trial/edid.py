"""EDID: the chip reads the 128 bytes with which a monitor describes itself, over the cable's I2C, 100 kHz."""
from i2c_script import *  # noqa: F403
from i2c_script import slow as c  # noqa: F401


def text(tag, words):
    return [0, 0, 0, tag, 0, *(words + b"\n").ljust(13)]


DATA = [0, 255, 255, 255, 255, 255, 255, 0]
DATA += [0x10, 0xAC, 0x34, 0x12, *(20261226).to_bytes(4, "little"), 52, 36]  # DEL, product 1234, week 52 of 2026
DATA += [1, 3, 0x80, 52, 29, 120, 0xEA]                                      # 1.3, digital, 52x29 cm, gamma 2.2
DATA += [0xEE, 0x95, 0xA3, 0x54, 0x4C, 0x99, 0x26, 0x0F, 0x50, 0x54]         # sRGB
DATA += [0x21, 0x08, 0x00, 0xD1, 0xC0, *[1, 1] * 7]                          # 640x480, 800x600, 1024x768; 1920x1080
DATA += [0x02, 0x3A, 0x80, 0x18, 0x71, 0x38, 0x2D, 0x40, 0x58, 0x2C, 0x45, 0, 0x09, 0x25, 0x21, 0, 0, 0x1E]  # 1080p60
DATA += text(0xFF, b"CM-0001") + text(0xFC, b"CHIPMUNK") + [0, 0, 0, 0xFD, 0, 50, 75, 30, 83, 17, 0, *b"\n      "]
DATA += [0]
DATA += [-sum(DATA) & 0xFF]
assert len(DATA) == 128
FILES = script(write(0x50, 0), read(0x50, *DATA), STOP)
DECODE, MORE = decode("edid"), ["-A", "edid"]
WANT = ["Offset: 0", "EDID", "Header", "DEL", "Product 0x1234", "Serial 20261226", "Manufactured week 52, 2026", "Version 1", "Revision 3",
        "Physical size: 52x29cm", "Gamma: 2.20", "Supported standard modes: 1920x1080@60Hz", "Pixel clock: 148.50 MHz",
        "Horizontal active: 1920, blanking: 280", "Vertical active: 1080, blanking: 45", "CM-0001", "CHIPMUNK",
        "Extensions present: 0", f"Checksum: {DATA[-1]} (OK)"]
