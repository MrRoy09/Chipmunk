"""MRF24J40 radio on SPI: the chip resets it, sets and reads registers, fills the send buffer, says go, reads a frame."""
from spi_script import *  # noqa: F403

c, FLAGS = setup()


def short(reg, value=None, back=0):
    return send(reg << 1 | 1, value) if value is not None else send(reg << 1, 0, back=[back])


def far(reg, value=None, back=0):
    word = 0x8000 | reg << 5 | (value is not None) << 4
    return send(word >> 8, word & 0xFF, value or 0, back=[] if value is not None else [back])


FRAME, HEARD = [0x03, 0x05, 0x41, 0x88, 0x2A], [0x05, 0x02, 0x00, 0x2A]
FILES = script(short(0x2A, 0x07), far(0x200, 0x03), far(0x200, back=0x03), *[far(n, b) for n, b in enumerate(FRAME)], short(0x1B, 0x01),
               short(0x24, back=0x00), *[far(0x300 + n, back=b) for n, b in enumerate(HEARD)], short(0x0D, 0x01))
DECODE, MORE = decode("mrf24j40"), ["-A", "mrf24j40"]
WANT = ["SOFTRST: 0x7", "RFCON0: 0x3", "RFCON0: 0x3", "TX:0x0: 0x3", "TX:0x4: 0x2a", "TX frame: 03 05 41 88 2A", "TXNCON: 0x1", "TXSTAT: 0x0",
        "RX:0x300: 0x5", "RX frame: 05 02 00 2A", "RXFLUSH: 0x1"]
