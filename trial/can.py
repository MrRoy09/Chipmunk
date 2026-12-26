"""CAN, 1 Mbit/s: the chip sends three frames and the testbench acknowledges them. test/can_config.py as it was, set for 4 data bytes."""
import can_config
from can_config import frame_bytes, frame_length
from chipmunk import address

FRAMES = [(0x123, [0xDE, 0xAD, 0xBE, 0xEF]), (0x7A5, [0, 0, 0, 0]), (0x001, [0xFF, 0xFF, 0x55, 0xAA])]


class c:  # the settings, then the host's words for the length
    writes = staticmethod(lambda: [*can_config.c.writes(), *frame_length(4)])


assert address("cnt", 2) == frame_length(4)[0][0]
FILES = {"script": [n for i, d in FRAMES for n in (len(frame_bytes(i, d)), *frame_bytes(i, d))] + [0xFFFF]}
RATE = 20_000_000
DECODE = "can:can_rx=0:nominal_bitrate=1000000"
WANT = [w for i, d in FRAMES for w in ("Start of frame", f"Identifier: {i} (0x{i:x})", "standard frame", "Data length code: 4", *[f"Data byte {n}: 0x{b:02x}" for n, b in enumerate(d)],
                                       "CRC-15 sequence", "CRC delimiter: 1", "ACK slot: ACK", "End of frame")]
