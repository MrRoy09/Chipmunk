"""ARM ETMv3, the record of every instruction a processor ran, 1 Mbaud: the chip is the trace port."""
from uart_script import *  # noqa: F403

c, FLAGS = setup(1_000_000)
START = 0x08000100
SYNC = [0, 0, 0, 0, 0, 0x80, 0x08, 0x20, *(START | 1).to_bytes(4, "little")]  # tracing begins, thumb state
FILES = script(([*SYNC, 0x80 | 3 << 2, 0x80 | 1 << 6 | 2 << 2, 1 | 0x2A, 0x80 | 1 << 2, 0x7E, 0x76, 0x0C], []))
RATE = 10_000_000
DECODE, MORE = decode(1_000_000, "arm_etmv3"), ["-A", "arm_etmv3"]
WANT = ["Synchronization", "I-Sync: Tracing enabled, PC 0x08000100, thumb state", "PC 0x08000100", "PC 0x08000102", "PC 0x08000104", "3 instructions executed",
        "2 instructions executed, 1 skipped due to condition codes", "Branch to 0x0800012a", "PC 0x0800012a", "1 instructions executed",
        "Exception entry", "Exception exit", "Trigger event"]
