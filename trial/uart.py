"""UART, 115200 baud, both ways: the chip sends a line and takes in the answer."""
from uart_script import *  # noqa: F403

c, FLAGS = setup(115200)
FILES = script((b"ping \x00\xff\n", b"pong\xa5"))
RATE = 6_000_000
DECODE, MORE = "uart:tx=0:rx=2:baudrate=115200", ["-A", "uart=tx-data:rx-data"]
WANT = [f"uart-1: {b:02X}" for b in b"ping \x00\xff\npong\xa5"]
