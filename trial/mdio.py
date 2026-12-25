"""MDIO: the chip is the controller, the testbench an Ethernet PHY at address 9.

test/mdio_config.py and its read() and write() as the repository had them.
"""
import mdio_config
from mdio_config import read, write

c = mdio_config.c
# (data bytes, drive bytes, is it a read, the value)
FRAMES = [(*write(9, 4, 0x01E1), 0, 0x01E1), (*read(9, 4), 1, 0x01E1), (*read(9, 2), 1, 0x0022)]
FILES = {"frames": [n for data, drive, is_read, value in FRAMES for n in (*data, *drive, is_read, value >> 8, value & 255)]}
RATE = 60_000_000
DECODE = "mdio:mdc=0:mdio=1"
WANT = [w for data, drive, is_read, value in FRAMES for w in (
    "PRE #32", "ST (Clause 22)", "OP: READ" if is_read else "OP: WRITE", "PHYAD: 09", f"REGAD: {data[5] >> 2 & 31:02d}", "TA",
    f"DATA: {value:04X}", f"{'READ: ' if is_read else 'WRITE:'} {value:04X} PHYAD: 09 REGAD: {data[5] >> 2 & 31:02d}")]
