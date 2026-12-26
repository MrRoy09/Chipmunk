"""ARM ITM, what a Cortex-M prints on its trace pin (SWO), 1 Mbaud: the chip is the processor.

Text and a word from software, then an interrupt, a data watchpoint, a PC sample and a time from the hardware.
"""
from uart_script import *  # noqa: F403

c, FLAGS = setup(1_000_000)
TEXT = b"chipmunk"
PRINT = [n for b in TEXT for n in (0x01, b)]
FILES = script(([0, 0, 0, 0, 0, 0x80, *PRINT], []), ([0x0B, 0xEF, 0xBE, 0xAD, 0xDE], []),
               ([0x0E, 0x1F, 0x10, 0xC0, 0x90, 0x01, 0x0E, 0x1F, 0x20], []), ([0x8F, 0x78, 0x56, 0x34, 0x12, 0x17, 0x2A, 0x01, 0x00, 0x08], []))
RATE = 10_000_000
DECODE, MORE = decode(1_000_000, "arm_itm"), ["-A", "arm_itm"]
WANT = ['0: "chipmunk"', "1: 0xdeadbeef", "Enter: IRQ 15", "Timestamp: 144 (exact)", "Exit: IRQ 15", "Watchpoint 0: Write data 0x12345678", "PC: 0x0800012a"]
