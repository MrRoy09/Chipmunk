"""STM32 over JTAG: the chip is the debugger. It reads the IDCODE, powers the debug port up, and asks the memory port for a word.

An STM32 has two TAPs in a row: 5 bits of instruction for the boundary scan, left in BYPASS, and 4 for the processor's;
each data register is a bit longer for the TAP in BYPASS.
"""
from jtag_script import *  # noqa: F403

BYPASS = 0b11111 << 4


def ask(data, address, read):
    return data << 3 | address << 1 | read


OK = 0b010
FILES = script((1, 9, BYPASS | 0b1110, 1 << 4 | 1), (0, 33, 0, 0x3BA00477),
               (1, 9, BYPASS | 0b1010, 1 << 4 | 1), (0, 36, ask(0x50000000, 0b01, 0), OK),
               (1, 9, BYPASS | 0b1011, 1 << 4 | 1), (0, 36, ask(0x08000000, 0b01, 0), OK),
               (1, 9, BYPASS | 0b1011, 1 << 4 | 1), (0, 36, ask(0, 0b11, 1), 0xF0000000 << 3 | OK),
               (1, 9, BYPASS | 0b1010, 1 << 4 | 1), (0, 36, ask(0, 0b11, 1), 0x20005000 << 3 | OK))
DECODE, MORE = JTAG + ",jtag_stm32", ["-A", "jtag_stm32"]
WANT = ["IR (BS TAP): BYPASS", "IR (M3 TAP): IDCODE", "Manufacturer: ARM Ltd.", "Part: JTAG-DP", "IDCODE: 0x3ba00477 (ARM Ltd.: JTAG-DP/JTAG-DP)",
        "IR: DPACC", "New transaction: DATA: 0x50000000, A: DP CTRL/STAT, RnW: Write request", "Previous transaction result: DATA: 0x0, ACK: OK/FAULT",
        "IR: APACC", "New transaction: DATA: 0x8000000, A: 01, RnW: Write request", "IR: APACC", "New transaction: DATA: 0x0, A: 11, RnW: Read request",
        "Previous transaction result: DATA: 0xf0000000, ACK: OK/FAULT", "IR: DPACC", "New transaction: DATA: 0x0, A: DP RDBUFF, RnW: Read request", "Previous transaction result: DATA: 0x20005000, ACK: OK/FAULT"]
