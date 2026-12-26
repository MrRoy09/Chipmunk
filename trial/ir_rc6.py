"""RC-6 infrared remote, mode 0, two buttons. As for RC-5, sigrok gets the output of a receiver module."""
import wave_config
import waves
from fit import Draft, fit
from frames import script

c = Draft()
wave_config.player(c, waves.RC6_CELL, rest=0, carrier=833)
c.glue(4, lambda done, y: done | y, "cnt1", "glue4")  # no light before the shift register's first 1s are gone
c.calls = [x for x in c.calls if x[0] != "pin"]
c.pin(0, out="glue3", oe="glue4")
c = fit(c)
KEYS = [(0x00, 0x0C, 0), (0x27, 0xA5, 1)]
BENCH, FLAGS, FILES = "frames", ["+low"], script(*[(waves.pack(waves.rc6(*k), 0), 30000) for k in KEYS])
RATE, TAIL = 1_000_000, 0.01
DECODE = "ir_rc6:ir=7"
WANT = [w for a, k, t in KEYS for w in ("Synchronisation", "Startbit", "Field: 0", f"Toggle: {t}", f"Address: {a:02X}", f"Data: {k:02X}")]
