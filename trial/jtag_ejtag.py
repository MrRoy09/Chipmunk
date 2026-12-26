"""EJTAG, the debug port of MIPS processors: the chip is the debugger. It reads what the processor is, then serves one
fetch: the processor waits for an instruction, the chip reads the address, gives the word and lets it go on."""
from jtag_script import *  # noqa: F403

ID, IMP, DATA, ADDRESS, CONTROL = 1, 3, 9, 8, 10
PRACC, SERVE = 1 << 18, 1 << 15 | 1 << 14
STATUS = 2 << 29 | PRACC | SERVE | 1 << 3  # a word, wanted, the probe serves, in debug mode


def register(name, value, gives):
    return (1, 5, name, 1), (0, 32, value, gives)


# A debugger asks CONTROL over and over until the processor wants something. The decoder needs that too: it
# shows what a data register scan had at the next one.
FILES = script(*register(ID, 0, 0x1000024F), *register(IMP, 0, 0x60414000), *register(CONTROL, PRACC | SERVE, STATUS ^ PRACC), (0, 32, PRACC | SERVE, STATUS), (0, 32, PRACC | SERVE, STATUS),
               *register(ADDRESS, 0, 0xFF200200), *register(DATA, 0x3C08BFC0, 0), *register(CONTROL, SERVE, STATUS), (0, 32, PRACC | SERVE, STATUS ^ PRACC))
DECODE, MORE = JTAG + ",jtag_ejtag", ["-A", "jtag_ejtag"]
WANT = ["IDCODE: Select Device Identification (ID) register (0x01)", "IMPCODE: Select Implementation register (0x03)", "IMPLEMENTATION",
        "CONTROL: Select EJTAG Control register (0x0A)", "CONTROL\n", "No pending processor access", "CONTROL\n", "Access: word", "Pending processor access", "In debug mode",
        "ADDRESS: Select Address register (0x08)", "ADDRESS\n", "DATA: Select Data register (0x09)", "DATA\n", "CONTROL: Select EJTAG Control register (0x0A)",
        "Finish processor access", "PrAcc: Load/Fetch, A: 0xFF200200, D: 0x3C08BFC0"]
