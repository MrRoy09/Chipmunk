"""DALI lighting: the chip sets lamp 5 to a level, asks it for its state, and turns everything off. test/dali_config.py as it was."""
import dali_config
from frames import script

c = dali_config.c
BENCH, FILES = "frames", script(([5 << 1, 0x80], 25000), ([5 << 1 | 1, 0x90], 25000), ([0xFF, 0x00], 25000))
RATE, TAIL = 250_000, 0.01
DECODE = "dali:dali=0"
WANT = ["Startbit: 1", "Arc Power Level", "Short address: 5", "Arc Power Level: 128", "Short address: 5", "Command: 144 (", "BROADCAST", "Command: 0 ("]
