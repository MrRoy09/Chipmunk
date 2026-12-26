"""Oregon Scientific weather sensor (THGN800, version 3 code): the chip gives a 433 MHz sender's data pin
21.5 degrees and 47% humidity on channel 1. The levels as in ook.py."""
import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, 29297, rest=0)
nibbles = [0xF, 8, 2, 4, 1, 0x5, 0xC, 0, 5, 1, 2, 0, 7, 4, 0]  # sensor, channel, code, flags, 21.5 low digit first, +, 47, spare
nibbles += [sum(nibbles) & 15, sum(nibbles) >> 4]
BITS = [1] * 24 + [0, 1, 0, 1] + [n >> i & 1 for n in nibbles for i in range(4)] + [0] * 4
BENCH, FLAGS = "player", ["+low"]
FILES = {"bytes": waves.pack([v for b in BITS for v in (b, 1 - b)], 0)}
RATE, TAIL = 100_000, 0.02
DECODE, MORE = "ook:data=0,ook_oregon", ["-A", "ook_oregon"]
WANT = ["Oregon v3 Preamble", "Sync", "SensorID: f824", "Ch: 1", "THGN800,THGN801,THGR810 - Temp_Hum", "Ch 1", "Batt OK", "+21.5", "Hum 47%", "Checksum OK"]
