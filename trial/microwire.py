"""Microwire: the chip reads a word of a 93C46 (16-bit words): a start bit, 2 of opcode, 6 of address, 16 of data.

25 clocks: the chip lets the first 7 of 32 go by without one.
"""
from spi_script import *  # noqa: F403

c, FLAGS = setup(half=40, cs_high=1, skip=7)
FLAGS = FLAGS + ["+late"]
READ, WRITE, ERASE, ENABLE, DISABLE = 0b10 << 6, 0b01 << 6, 0b11 << 6, 0b0011 << 4, 0


def read(address, word):
    """The part's 0 before the word comes with the last address bit."""
    return send(1, READ | address, 0, 0, back=[0xFF, 0xFE, *word.to_bytes(2, "big")])


FILES = script(read(0x15, 0xBEEF))
DECODE, MORE = "microwire:cs=2:sk=0:si=1:so=3", ["-A", "microwire"]
SI = f"{READ | 0x15:08b}" + "0" * 16
SO = "11111110" + f"{0xBEEF:016b}"
WANT = ["Start bit"] + [w for si, so in zip(SI, SO) for w in (f"SI bit: {si}", f"SO bit: {so}")]
