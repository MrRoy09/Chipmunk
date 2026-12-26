"""LEDs with a clock, such as the WS2801, on SPI: the chip sets the colours of a strip of five."""
from spi_script import *  # noqa: F403

c, FLAGS = setup(half=30)  # 1 MHz
COLOURS = [0xFF0000, 0x00FF00, 0x0000FF, 0x123456, 0xC0FFEE]
FILES = script(send(*[b for v in COLOURS for b in v.to_bytes(3, "big")]))
DECODE, MORE = decode("rgb_led_spi"), ["-A", "rgb_led_spi"]
WANT = [f"#{v:06x}" for v in COLOURS]
