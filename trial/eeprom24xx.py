"""24xx EEPROM on I2C: the chip writes one byte and a page of 8, reads one place, then 8 in a row, and one more where it is."""
from i2c_script import *  # noqa: F403

PAGE = list(b"chipmunk")
FILES = script(write(0x50, 0x21, 0x5A), STOP, write(0x50, 0x40, *PAGE), STOP, write(0x50, 0x21), read(0x50, 0x5A), STOP,
               write(0x50, 0x40), read(0x50, *PAGE), STOP, read(0x50, 0xFF), STOP)
DECODE, MORE = decode("eeprom24xx"), ["-A", "eeprom24xx"]
TEXT = " ".join(f"{b:02X}" for b in PAGE)
WANT = ["Byte write (addr=21, 1 byte): 5A", f"Page write (addr=40, 8 bytes): {TEXT}", "Random access read (addr=21, 1 byte): 5A",
        f"Sequential random read (addr=40, 8 bytes): {TEXT}", "Data byte 48: FF", "Current address read: FF"]
