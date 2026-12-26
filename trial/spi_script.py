"""Scripts for trial/spi_script_tb.sv: an SPI device's messages, for the controller of trial/spi_host.py."""
import spi_host

BENCH = "spi_script"
RATE = 60_000_000
TURN = [0xFFFE]  # the level on out0 turns over; it starts low


def setup(half=5, mode=0, cs_high=0, skip=0, sdio=0):
    """The settings, and the testbench's arguments to match."""
    flags = [f"+mode={mode}", f"+skip={skip}", *["+cs_high"] * cs_high, *["+sdio"] * sdio]
    return spi_host.controller(half, mode, cs_high, skip, sdio), flags


def send(*data, back=()):
    """One chip select: the bytes out, and the device's last bytes (FF before them)."""
    return [len(data), *data, *[0xFF] * (len(data) - len(back)), *back]


def wait(us):
    return [0xFFFD, us]


def script(*parts):
    return {"script": [n for part in parts for n in part] + [0xFFFF]}


def decode(name, mode=0, options="", more=""):
    return f"spi:clk=0:mosi=1:cs=2:miso=3:cpol={mode >> 1}:cpha={mode & 1}{more}" + (f",{name}{options}" if name else "")
