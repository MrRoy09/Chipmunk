"""DSI, the lamp dimming code before DALI: the chip sets three levels. The wave player; the host works out the levels.

1200 baud, that is 1200 half bits a second as the decoder takes it; a start bit, 8 bits and 4 stop bits; the wire rests low. My sources do not show which way round a 1 is, so
that follows the decoder: a 1 is high, then low, and the start bit is a 0.
"""
import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, 50000, rest=0)
LEVELS = [0xFF, 0x80, 0x19]
BENCH, FLAGS = "player", ["+low"]
HALVES = {"0": [0, 1], "1": [1, 0]}
FILES = {"bytes": waves.pack([0] * 8 + [h for v in LEVELS for h in [x for b in f"0{v:08b}" for x in HALVES[b]] + [0] * 14], 0)}
RATE = 250_000
DECODE, TAIL = "dsi:dsi=0", 0.02
WANT = [w for v in LEVELS for w in (f"Data: {v:02X}", f"Level: {int(v / 2.55)}%")]
