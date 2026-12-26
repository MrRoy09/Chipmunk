"""93C46 EEPROM, 16-bit words, on Microwire: writes on, erase, write, read, writes off."""
from microwire import *  # noqa: F403

FILES = script(send(1, ENABLE), send(1, ERASE | 0x2A), wait(50), send(1, WRITE | 0x2A, 0xC0, 0xDE), wait(50), read(0x2A, 0xC0DE), send(1, DISABLE))
DECODE, MORE = DECODE + ",eeprom93xx:addresssize=6:wordsize=16", ["-A", "eeprom93xx"]
WANT = ["Write enable", "Erase word", "Address: 0x002a", "Write word", "Address: 0x002a", "Data: 0xc0de", "Read word", "Address: 0x002a",
        "Data: 0xc0de", "Write disable"]
