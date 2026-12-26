"""A 433 MHz remote for sockets (PT2262 and the like, here a Maplin L95AR): the chip gives the radio's data pin
the word for button B, twice. A place is 0, 1 or open; the wave player sends 8 cells of 320 us for each."""
import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, 19200, rest=0)
SHAPE = {"0": "10001000", "1": "11101110", "f": "10001110"}
WORD = "00f0ff" + "f0fff0"  # six switches, then the button and on/off
SYNC = "1" + "0" * 31
BENCH, FLAGS = "player", ["+low"]
FILES = {"bytes": waves.pack([int(v) for v in ("".join(SHAPE[p] for p in WORD) + SYNC) * 2], 0)}
RATE = 100_000
DECODE = "rc_encode:data=0:remote=maplin_l95ar"
once = [f"rc_encode-1: {p}\n" for p in WORD] + ["Addr 1:on 2:on 3:off 4:on 5:off 6:off", "Button B ON/OFF"]
WANT = once + ["Sync"] + once
