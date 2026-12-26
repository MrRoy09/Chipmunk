"""IEEE-488, the same bus as GPIB and the same run as trial/gpib.py, read by sigrok's other decoder."""
from gpib import FILES, RATE, WIRES, c  # noqa: F401

BENCH = "gpib"
DECODE = "ieee488:" + ":".join(f"{name}={n}" for n, name in enumerate("dio1 dio2 dio3 dio4 dio5 dio6 dio7 dio8 eoi dav nrfd ndac ifc srq atn ren".split()))
WANT = ["Unlisten", "Listen 5", "2a", "52", "53", "54", "0a", "EOI", "*RST[LF]", "Unlisten", "Device Clear", "Unlisten"]
