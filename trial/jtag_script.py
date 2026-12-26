"""Scripts for trial/jtag_script_tb.sv: scans of a TAP by test/jtag_config.py."""
import jtag_config
from jtag_config import scan

c = jtag_config.c
BENCH, RATE = "jtag_script", 60_000_000
JTAG = "jtag:tck=0:tdi=1:tms=2:tdo=3"


def script(*scans):
    """scans: (instruction register?, bits, the value the chip shifts in, the one it gets)"""
    out = []
    for n, (ir, bits, value, gives) in enumerate(scans):
        tms, tdi, start = scan(bits, value, instruction=ir, reset=n == 0)
        assert len(tms) <= 8
        out += [len(tms), *tms, *tdi, int(ir), bits, value, gives]
    return {"scans": out + [0]}
