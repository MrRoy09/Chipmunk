"""RC-5 infrared remote: volume up on a television, twice. The chip lights the LED with a 36 kHz carrier; sigrok
gets what a receiver module makes of it, as its decoder takes no carrier."""
import wave_config
import waves
from fit import Draft, fit
from frames import script

c = Draft()
wave_config.player(c, waves.RC5_CELL, rest=0, carrier=833)
c.glue(4, lambda done, y: done | y, "cnt1", "glue4")  # no light before the shift register's first 1s are gone
c.calls = [x for x in c.calls if x[0] != "pin"]
c.pin(0, out="glue3", oe="glue4")
c = fit(c)
KEYS = [(0, 16, 0), (0, 33, 1)]
BENCH, FLAGS, FILES = "frames", ["+low"], script(*[(waves.pack(waves.rc5(*k), 0), 30000) for k in KEYS])
RATE = 1_000_000
DECODE = "ir_rc5:ir=7"
WANT = ["Startbit1: 1", "Startbit2: 1", "Togglebit: 0", "Address: 0 (TV", "Command: 16 (Volume up)",
        "Startbit1: 1", "Startbit2: 1", "Togglebit: 1", "Address: 0 (TV", "Command: 33 (Program down)"]
