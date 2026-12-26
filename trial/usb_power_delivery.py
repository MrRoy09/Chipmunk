"""USB Power Delivery, 300 kbit/s on the CC wire: the chip is the charger. It says what it can give, takes the phone's
request as read and says yes, and that the power is there. The wave player; the host works out the bits.

A bit is two cells: the level changes at the start of every bit, and in the middle of a 1. The analog part of CC (its
levels of 0 and 1.1 V and the slopes) needs a driver outside the chip. The phone's side is not here.
"""
import zlib

import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, 100, rest=0)
CODE = [0x1E, 0x09, 0x14, 0x15, 0x0A, 0x0B, 0x0E, 0x0F, 0x12, 0x13, 0x16, 0x17, 0x1A, 0x1B, 0x1C, 0x1D]
SYNC1, SYNC2, END = 0x18, 0x11, 0x0D


def packet(kind, number, words=()):
    head = len(words) << 12 | number << 9 | 1 << 8 | 1 << 6 | 1 << 5 | kind  # source of power and data, revision 2
    data = b"".join([head.to_bytes(2, "little"), *[w.to_bytes(4, "little") for w in words]])
    data += zlib.crc32(data).to_bytes(4, "little")
    symbols = [SYNC1, SYNC1, SYNC1, SYNC2] + [CODE[n] for b in data for n in (b & 15, b >> 4)] + [END]
    out, level = [], 0
    for b in [0, 1] * 32 + [s >> i & 1 for s in symbols for i in range(5)]:
        level ^= 1
        out.append(level)
        level ^= b
        out.append(level)
    return out + ([] if level else [1, 1]) + [0] * 40  # one more edge ends the last bit, and the wire rests low


def fixed(volts, amps):
    return round(volts / 0.05) << 10 | round(amps / 0.01)


BENCH, FLAGS = "player", ["+low"]
FILES = {"bytes": waves.pack([0] * 8 + packet(1, 0, [fixed(5, 3), fixed(9, 3), fixed(20, 2.25)]) + packet(3, 1) + packet(6, 2), 0)}
RATE, TAIL = 12_000_000, 0.003
DECODE = "usb_power_delivery:cc1=0"
WANT = ["SOP", "(r2) SRC[0]: SOURCE CAP", "[1] [Fixed] 5V 3A (15W)", "[2] [Fixed] 9V 3A (27W)", "[3] [Fixed] 20V 2.25A (45W)", "CRC:", "EOP",
        "(r2) SRC[1]: ACCEPT", "CRC:", "EOP", "(r2) SRC[2]: PS RDY", "CRC:", "EOP"]
