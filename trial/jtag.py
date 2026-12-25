"""JTAG: the chip is the controller, the testbench a chip's TAP with an IDCODE.

test/jtag_config.py and its scan() as the repository had them: reset, write the instruction
IDCODE into the 4-bit instruction register, read the 32-bit data register.
"""
import jtag_config
from jtag_config import scan

c = jtag_config.c
IDCODE = 0x4BA00477
SCANS = [scan(4, 0xE, instruction=True, reset=True), scan(32)]
assert all(len(tms) <= 8 for tms, tdi, start in SCANS)
FILES = {"scans": [n for tms, tdi, start in SCANS for n in (len(tms), *tms, *tdi)]}
RATE = 60_000_000
DECODE = "jtag:tck=0:tdi=1:tms=2:tdo=3"
WANT = ["TEST-LOGIC-RESET", "RUN-TEST/IDLE", "SHIFT-IR", "IR TDI: 1110 (0xe), 4 bits", "IR TDO: 0001 (0x1), 4 bits",
        "SHIFT-DR", "DR TDI: 00000000000000000000000000000000 (0x0), 32 bits",
        f"DR TDO: {IDCODE:032b} (0x{IDCODE:x}), 32 bits", "RUN-TEST/IDLE"]
