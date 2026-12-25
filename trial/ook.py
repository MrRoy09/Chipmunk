"""On-off keying: the chip gives the data pin of a 433 MHz sender a Manchester packet.

The repository's wave player; the host works out the levels. The packet has the form of an
Oregon Scientific weather sensor's (version 3): 1024 bits a second, 24 ones, 0101, then data.
"""
import wave_config
import waves
from chipmunk import Config

CELL = 29297  # half a bit of 1/1024 s
c = Config()
wave_config.player(c, CELL, rest=0)
DATA = 0xF8243C5A
BITS = [1] * 24 + [0, 1, 0, 1] + [DATA >> i & 1 for i in range(31, -1, -1)]
AFTER = [0, 0, 0, 0]  # the decoder cannot tell where a packet ends and loses its last bits
FILES = {"bytes": waves.pack([v for b in BITS + AFTER for v in (b, 1 - b)], 0)}
BENCH, FLAGS = "player", ["+low"]
RATE = 100_000
TAIL = 0.02  # the decoder reads a packet once the wire has been still for a while
DECODE = "ook:data=0"
WANT = ["\n".join(f"ook-1: {b}" for b in BITS), "ook-1: T"]
