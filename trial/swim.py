"""SWIM, the one wire that programs an STM8: the chip is the programmer. It wakes the port, writes a byte to the
processor's memory and reads one back. Each bit is 22 clocks of 8 MHz; the wave player's cell is two of them."""
import waves
from fit import fit
from lanes import *  # noqa: F403

c = Draft()
serial(c, 15, lanes=1, hear=(0,))
drive(c, {0: 0}, open_drain=(0,))
c = fit(c)


def bits(values):
    return [v for b in values for v in ([0] + [1] * 10 if b else [0] * 10 + [1])]


def frame(value, size):
    b = [value >> i & 1 for i in range(size - 1, -1, -1)]
    return bits([0, *b, sum(b) & 1])


def heard(at, values):
    """What the target sends from cell `at` on: the middle of each bit. It may start up to a cell late."""
    cells = [(at + 11 * n + 5, b) for n, b in enumerate(values)]
    return [(0, k if k % 8 != 7 else k + 1, b) for k, b in cells]


def message(value, size, answer=()):
    """A frame, the target's bit that says it got it, and what else it sends."""
    f = frame(value, size)
    level = f + [1] * (11 * (1 + len(answer)) + 30)
    return [waves.pack(level, 1)], 20, heard(len(f), [1, *answer])


def data(v):
    b = [v >> i & 1 for i in range(7, -1, -1)]
    return [1, *b, sum(b) & 1]


ENTRY = [0] * 64 + ([1] * 2000 + [0] * 2000) * 4 + ([1] * 1000 + [0] * 1000) * 4 + [1] * 400  # 16 us, 4 pulses at 1 kHz, 4 at 2 kHz
WOTF, ROTF = 2, 1


def access(command, address, *more):
    return [message(command, 3), message(1, 8), message(address >> 16, 8), message(address >> 8 & 255, 8), more[0]]


BENCH, FLAGS = "swim", ["+lanes=1"]
FILES = script(([waves.pack(ENTRY, 1)], 100, []), *access(WOTF, 0x007F80, message(0x80, 8)), message(0xA0, 8),
               *access(ROTF, 0x005230, message(0x30, 8, data(0xC5))), ([waves.pack(bits([1]) + [1] * 30, 1)], 20, []))
RATE, SR = 24_000_000, True
DECODE = "swim:swim=0"
WANT = ["enter sequence", "synchronization frame", "write on-the-fly", "byte count 0x01", "address 0x007f80", "0xa0", "read on-the-fly", "byte count 0x01", "address 0x005230", "0xc5", "ack"]
