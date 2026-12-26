"""DCF77, the German time signal, as a receiver module gives it: the chip plays 21:47 on Saturday 26 December 2026.

One bit a second, 100 ms high for a 0 and 200 ms for a 1; no pulse in second 59. The host sends cells of 1 ms.
"""
import wave_config
import waves
from chipmunk import Config

SCALE = 10_000  # over a minute
c = Config()
wave_config.player(c, 60_000 // SCALE * 100, rest=0)  # cells of 100 ms here; at real time 100 of 1 ms, as a CNT ends at 1.09 ms


def bcd(value, bits):
    v = value // 10 << 4 | value % 10
    return [v >> i & 1 for i in range(bits)]


def even(bits):
    return bits + [sum(bits) & 1]


BITS = [0] * 18 + [1, 0, 1] + even(bcd(47, 7)) + even(bcd(21, 6)) + even(bcd(26, 6) + bcd(6, 3) + bcd(12, 5) + bcd(26, 8))
assert len(BITS) == 59
second = {0: [1] + [0] * 9, 1: [1, 1] + [0] * 8}
tenths = [v for b in BITS[-3:] for v in second[b]] + [0] * 10 + [v for b in BITS for v in second[b]] + [0] * 20
BENCH, FLAGS = "player", ["+low"]
FILES = {"bytes": waves.pack(tenths, 0)}
RATE = 10_000
DECODE = "dcf77:data=0"
WANT = ["Start of minute (always 0)", "Special bits: 00000000000000", "CET: in effect", "Start of encoded time (always 1)", "Minutes: 47", "Minute parity: OK",
        "Hours: 21", "Hour parity: OK", "Day: 26", "Day of week: 6 (Saturday)", "Month: 12 (December)", "Year: 26", "Date parity: OK"]
ALLOW = [f"dcf77-1: Unknown bit {n}: {b}" for n, b in enumerate(BITS[-3:])]  # the seconds before the first whole minute
