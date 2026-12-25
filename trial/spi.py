"""SPI: the chip is the controller. The same run as cc1101.py, read by sigrok's SPI decoder alone."""
from cc1101 import c, COMMANDS, FILES, RATE  # noqa: F401

BENCH = "cc1101"
DECODE = "spi:clk=0:mosi=1:cs=2:miso=3"
MORE = ["-A", "spi=mosi-transfer:miso-transfer"]
WANT = [" ".join(f"{b:02X}" for b in bytes_) for sent, back, shown in COMMANDS for bytes_ in (back, sent)]
