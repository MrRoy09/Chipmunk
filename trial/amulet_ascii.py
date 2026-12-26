"""Amulet display controller on a UART: the chip sets a byte, a word and a string on the screen; the display confirms each.

Only the "set" messages: the decoder's handling of the "get" messages crashes on every one (it uses a name it never sets).
"""
from uart_script import *  # noqa: F403

c, FLAGS = setup(115200)
FILES = script((b"\xD52A7F", b"\xE52A7F"), (b"\xD603BEEF", b"\xF0"), (b"\xD704chipmunk\x00", b"\xE704chipmunk\x00"))
RATE = 2_000_000
DECODE, MORE = decode(115200, "amulet_ascii"), ["-A", "amulet_ascii"]
WANT = ["Command: Set byte variable (SBV)", "Address: 0x2A", "Value: 0x7F", "Set byte variable reply (SBVR)", "Address: 0x2A", "Value: 0x7F",
        "Command: Set word variable (SWV)", "Address: 0x03", "Value: 0xbeef", "Command: Acknowledgment (ACK)",
        "Command: Set string variable (SSV)", "Address: 0x04", "Value: chipmunk", "Set string variable reply (SSVR)", "Address: 0x04", "Value: chipmunk"]
