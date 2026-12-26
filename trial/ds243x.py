"""DS2432, 1 kbit of memory on 1-Wire: the chip fills the scratchpad, reads it back, and reads the memory."""
from onewire_script import *  # noqa: F403

ID, SHOWN = rom(0x33, 0x0000_0055_AA01)
WRITE, READ = [0x0F, 0x20, 0x00, *b"chipmunk"], [0xAA, 0x20, 0x00, 0x5F, *b"chipmunk"]
FILES = script(talk(MATCH_ROM, *ID, *WRITE, back=crc16(WRITE)), talk(MATCH_ROM, *ID, READ[0], back=[*READ[1:], *crc16(READ)]),
               talk(MATCH_ROM, *ID, 0xF0, 0x40, 0x00, back=[0x12, 0x34, 0x56]))
DECODE, MORE = decode("ds243x"), ["-A", "ds243x"]
DATA = "Data: " + ",".join(f"0x{b:02x}" for b in b"chipmunk")
WANT = [f"ROM: {SHOWN} (family code is 0x33, DS2432 detected)", "Function command: Write scratchpad", "Target address: 0x0020", DATA, "CRC: ok",
        "Function command: Read scratchpad", "Target address: 0x0020", "Data status (E/S): 0x5f", DATA, "CRC: ok",
        "Function command: Read memory", "Target address: 0x0040", "Data: 0x12", "Data: 0x34", "Data: 0x56"]
