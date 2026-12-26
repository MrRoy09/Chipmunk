"""LIN 2.x, 19200 baud: the chip is the commander, test/lin_config.py as it was. It sends one frame whole, and asks the testbench for another."""
import lin_config
from lin_config import checksum, header

c = lin_config.c
OUT, IN = [0x4A, 0x55, 0x93, 0xE5], [0x12, 0x34]
SEND, ASK = header(0x23), header(0x11)
FILES = {"script": [len(SEND) + len(OUT) + 1, *SEND, *OUT, checksum(OUT, SEND[1]), 0, len(ASK), *ASK, 3, *IN, checksum(IN, ASK[1])]}
RATE = 1_000_000
DECODE, MORE = "uart:rx=0:baudrate=19200,lin", ["-A", "lin"]
WANT = ["Break condition", "Sync", "ID: 23 Parity: ", "(ok)", *[f"Data: 0x{b:02X}" for b in OUT], f"Checksum: 0x{checksum(OUT, SEND[1]):02X}",
        "Break condition", "Sync", "ID: 11 Parity: ", "(ok)", *[f"Data: 0x{b:02X}" for b in IN], f"Checksum: 0x{checksum(IN, ASK[1]):02X}"]
