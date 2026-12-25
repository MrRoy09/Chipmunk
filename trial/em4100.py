"""EM4100: the chip is an RFID tag as a reader's receiver sees it, sending its 40 bits round after round.

The repository's wave player and host/waves.py as they were: 64 bits a round, each two cells
of 256 us.
"""
import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, waves.EM4100_CELL, rest=1)
TAG = 0x1A2B3C4D5E
FILES = {"bytes": waves.pack(waves.em4100(TAG) * 2, 1)}
BENCH = "player"
RATE = 200_000
DECODE = "em4100:data=0:polarity=active-high"
WANT = ["Header", "Version/customer: 1", "Version/customer: A", "Data: 2", "Data: B", "Data: 3", "Data: C", "Data: 4",
        "Data: D", "Data: 5", "Data: E", "Stop bit", "Column parity 4: OK", "Tag: 1A2B3C4D5E", "Header"]
