"""MDIO, the control port of Ethernet chips, 2.5 MHz, lanes 0 and 1, for mdio_tb.sv.
MDC pin0, MDIO pin1 (with the usual pull-up).

Queue read() or write() like the SWD parts, drive bytes in lane 1 first, then go0. A frame
has 8 bytes, which is all that the FIFO holds. RX FIFO 0 gets 8 bytes, see value().
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from swd_config import two_wire  # noqa: E402


def read(phy, reg):
    return [255] * 4 + [0x60 | phy >> 1, (phy & 1) << 7 | reg << 2 | 3, 255, 255], [255] * 5 + [0xFC, 0, 0]


def write(phy, reg, v):
    return [255] * 4 + [0x50 | phy >> 1, (phy & 1) << 7 | reg << 2 | 2, v >> 8, v & 255], [255] * 8


def value(data):
    """What a read gave; ValueError if no chip answered."""
    if data[5] & 1:
        raise ValueError("no answer")
    return data[6] << 8 | data[7]


c = two_wire(12, 0)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
