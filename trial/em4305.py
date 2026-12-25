"""EM4305: the chip is the reader that talks to an RFID tag by switching its 125 kHz field off.

The wave player of test/wave_config.py with a carrier: the host works out when the field is
on, in cells of 8 field periods (64 us), and the chip gives the field itself on pin0. A 1 is
32 periods of field, a 0 is 16 of field and 16 without; a command begins with 56 periods without.
"""
import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, cell=8 * 480, rest=1, carrier=240)


def parity(bits):
    return bits + [sum(bits) & 1]


def word(value):
    """32 bits, the low byte first, each byte with its parity, then the parity of each column."""
    data = [value >> 8 * n & 0xFF for n in range(4)]
    rows = [b for byte in data for b in parity([byte >> i & 1 for i in range(7, -1, -1)])]
    return rows + [(data[0] ^ data[1] ^ data[2] ^ data[3]) >> i & 1 for i in range(7, -1, -1)] + [0]


def command(bits):
    """The field for a command, and 3.6 ms of it after: the tag takes that as the end."""
    return [0] * 7 + [v for b in [0] + bits for v in ((1, 1, 1, 1) if b else (1, 1, 0, 0))] + [1] * 56


def write(address, value):
    return command(parity([0, 1, 0]) + parity([address >> i & 1 for i in range(4)] + [0, 0]) + word(value))


def login(password):
    return command(parity([0, 0, 1]) + word(password))


levels = [1] * 56 + write(3, 0xDEADBEEF) + login(0x12345678)
FILES = {"bytes": waves.pack(levels, 1)}
BENCH = "player"
RATE = 2_000_000
DECODE = "em4305:data=0"
WANT = ["First field stop", "Write word", "Row parity OK", "Addr: 3", "Data: EF", "Data: BE", "Data: AD", "Data: DE",
        "Column parity OK", "Stop bit", "First field stop", "Login", "Column parity OK", "Stop bit", "Login password: 12345678"]
ALLOW = []
