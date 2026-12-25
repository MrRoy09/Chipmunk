"""ARM TPIU: trace data of several sources, in frames of 16 bytes, over a UART.

The chip is the repository's RS-485 sender (test/rs485_config.py): a queued message goes out
without a pause, 115200 baud. The frames are the host's work: an even byte is either a
source number (its low bit is 1) or data whose low bit travels in the frame's last byte.
"""
import rs485_config

c = rs485_config.c
SYNC = [0xFF, 0xFF, 0xFF, 0x7F]


def frame(source, data):
    """A frame that names the source and carries 14 bytes from it."""
    assert len(data) == 14 and 0 < source < 0x70
    out, low = [source << 1 | 1], 0
    for i, b in enumerate(data, 1):
        if i % 2:
            out.append(b)
        else:
            out.append(b & 0xFE)
            low |= (b & 1) << i // 2
    return out + [low]


TEXT = b"chipmunk says hello, TPIU   "
OTHER = bytes(range(0xA1, 0xAF))
FILES = {"bytes": SYNC + frame(1, TEXT[:14]) + frame(2, OTHER) + frame(1, TEXT[14:])}
BENCH, FLAGS = "player", ["+go"]
RATE = 1_000_000
DECODE = "uart:rx=0:baudrate=115200,arm_tpiu:stream=1"
MORE = ["-A", "arm_tpiu"]
WANT = [f"0x{b:02x}" for b in TEXT[:14]] + ["Stream 1"] + ["Stream 2"] + [f"0x{b:02x}" for b in TEXT[14:]]
