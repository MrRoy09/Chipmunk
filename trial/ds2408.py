"""DS2408, 8 switches on 1-Wire: the chip sets them, reads its registers and clears the activity latches."""
from onewire_script import *  # noqa: F403

ID, SHOWN = rom(0x29, 0x0000_00AB_CDEF)
REGISTERS = [0x5A, 0x5A, 0xFF, 0x00, 0x00, 0x88, 0xFF, 0xFF]
ASK = [0xF0, 0x88, 0x00]
FILES = script(talk(MATCH_ROM, *ID, 0x5A, 0x5A, 0xA5, back=[0xAA, 0x5A]), talk(MATCH_ROM, *ID, *ASK, back=REGISTERS + crc16(ASK + REGISTERS)),
               talk(MATCH_ROM, *ID, 0xC3, back=[0xAA]), talk(MATCH_ROM, *ID, 0xF5, back=[0x5A, 0x5B]))
DECODE, MORE = decode("ds2408"), ["-A", "ds2408"]
WANT = [f"ROM: {SHOWN} (family code 0x29)", "(0x5a)", "Data: 0x5a (bit-inversion correct: 0xa5)", "Success", "(0xf0)", "Target address: 0x0088",
        *[f"Data: 0x{b:02x}" for b in REGISTERS + crc16(ASK + REGISTERS)], "(0xc3)", "(0xf5)", "PIO sample: 0x5b"]
