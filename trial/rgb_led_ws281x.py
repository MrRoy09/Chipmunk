"""WS2812 LEDs: the chip lights five, then changes them. test/ws2812_config.py as it was."""
import ws2812_config
from frames import script

c = ws2812_config.c
SHOWS = [[0xFF0000, 0x00FF00, 0x0000FF, 0x123456, 0xFFFFFF], [0xC0FFEE, 0, 0x808080]]
BENCH, FLAGS, FILES = "frames", ["+low"], script(*[([v >> s & 255 for v in show for s in (8, 16, 0)], 320) for show in SHOWS])
RATE = 24_000_000
DECODE = "rgb_led_ws281x:din=0"
WANT = [w for show in SHOWS for w in [f"#{v:06x}" for v in show] + ["RESET"]]
