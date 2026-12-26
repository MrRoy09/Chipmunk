"""ADF4351 frequency synthesizer on SPI: the chip writes its registers, 5 first and 0 last, for 2.4 GHz from 25 MHz.

The decoder shows a register when the next one begins, so register 0 is written once more at the end.
"""
from spi_script import *  # noqa: F403

c, FLAGS = setup()
INT, FRAC, MOD, PHASE = 96, 0, 2, 1
R0, R1 = INT << 15 | FRAC << 3, 1 << 27 | PHASE << 15 | MOD << 3 | 1
R2, R3, R4, R5 = 6 << 26 | 1 << 14 | 7 << 9 | 1 << 6 | 2, 150 << 3 | 3, 1 << 23 | 200 << 12 | 1 << 5 | 3 << 3 | 4, 1 << 22 | 3 << 19 | 5
FILES = script(*[send(*r.to_bytes(4, "big")) for r in (R5, R4, R3, R2, R1, R0, R0)])
DECODE, MORE = decode("adf435x"), ["-A", "adf435x"]
WANT = ["Register: 5", "Register: 4", "Register: 3", "Register: 2", "PD Polarity: Positive", "2.50mA", "Register: 1", "MOD: 2", "Phase: 1",
        "Prescalar: 8/9", "Register: 0", "FRAC: 0", "INT: 96"]
