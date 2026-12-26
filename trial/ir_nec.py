"""NEC infrared remote: two buttons of a television's remote, light and all. test/nec_config.py as it was."""
import nec_config
from frames import script

c = nec_config.c
KEYS = [(0x40, 0x12), (0x40, 0x1A)]
BENCH, FLAGS, FILES = "frames", ["+low"], script(*[([a, a ^ 255, k, k ^ 255], 40000) for a, k in KEYS])
RATE = 1_000_000
DECODE = "ir_nec:ir=0:polarity=active-high:cd_freq=38000"
WANT = [w for a, k in KEYS for w in ("Leader code", f"Address: 0x{a:02X}", f"Address#: 0x{a ^ 255:02X}", f"Command: 0x{k:02X}", f"Command#: 0x{k ^ 255:02X}", "Stop bit")][:-1]  # it shows a stop bit when the next message begins
