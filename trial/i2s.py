"""I2S audio, 16 bits, 46.9 kHz stereo: the chip sends a few samples. test/i2s_config.py as it was."""
import i2s_config
from frames import script

c = i2s_config.c
SAMPLES = [(0, 0), (0x1234, 0xFEDC), (0x7FFF, 0x8000), (0xA5A5, 0x0001), (0, 0)]
BENCH, FILES = "frames", script(([b for pair in SAMPLES for v in pair for b in (v >> 8, v & 255)], 100))
RATE = 12_000_000
DECODE = "i2s:sck=0:ws=2:sd=1"
WANT = [w for l, r in SAMPLES[1:4] for w in (f"Left channel: {l:08x}", f"Right channel: {r:08x}")]
