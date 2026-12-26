"""1-Wire, the bits: the chip resets the bus, finds a device and asks for its number."""
from onewire_script import *  # noqa: F403

ID, SHOWN = rom(0x28, 0x0000_0123_4567)
FILES = script(talk(READ_ROM, back=ID))
DECODE, MORE = "onewire_link:owr=0", ["-A", "onewire_link"]
WANT = ["Reset", "Presence: true"] + [f"Bit: {b >> i & 1}" for b in [READ_ROM, *ID] for i in range(8)]
