"""DMX512 stage lighting: the chip sends a whole packet of 512 channels and the start of the next. test/dmx_config.py as it was.

A whole one, as the decoder looks for the next break only after channel 512. And with a gap after every byte, which DMX512 allows: the decoder misses the start of a
byte that follows without one.
"""
import dmx_config
from frames import script

c = dmx_config.c
LEVELS = [n * 7 & 255 for n in range(1, 513)]
BENCH, FLAGS = "frames", ["+first", "+gap"]
FILES = script(([0, *LEVELS], 100), ([0, 255, 128], 100))
RATE, CUT = 4_000_000, True
DECODE = "dmx512:dmx=0"
WANT = ["Break", "MAB", "Start code", *[f"\ndmx512-1: {v} / {hex(v)}" for v in (0, *LEVELS)], "Interpacket", "Break", "MAB", "Start code", "0 / 0x0", "255 / 0xff", "128 / 0x80"]
