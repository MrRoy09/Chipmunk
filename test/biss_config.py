"""BiSS-C absolute encoder, 1 MHz, lane 0, for biss_tb.sv. MA (clock) pin0, SLO (data) pin1,
both through RS-422 converters. Reads the position only, no registers.

Queue 8 bytes of anything, then go0. RX FIFO 0 gets 8 bytes, see position(). That is enough
for 32 bits of position when the encoder is ready within 20 clocks. Leave 40 us in between.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from ssi_config import reader  # noqa: E402


def crc6(bits):
    crc = 0
    for b in bits:
        crc = (crc << 1 & 63) ^ (3 if crc >> 5 ^ b else 0)
    return crc ^ 63


def position(data, bits):
    """(position, error, warning); ValueError if it is damaged or the encoder was not ready."""
    s = "".join(f"{b:08b}" for b in data)
    start = s.find("1", s.find("0")) + 2  # acknowledge 0s, a 1 to start, a 0
    if start < 3 or s[start - 1] != "0" or len(s) < start + bits + 8:
        raise ValueError("no answer")
    v = [int(b) for b in s[start:start + bits + 8]]
    if crc6(v[:-6]) != int("".join(map(str, v[-6:])), 2):
        raise ValueError("damaged")
    return int(s[start:start + bits], 2), not v[bits], not v[bits + 1]


c = reader(30)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
