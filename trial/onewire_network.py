"""1-Wire, the addressing: the chip reads a device's number, calls it by that number, then speaks to all."""
from onewire_script import *  # noqa: F403

ID, SHOWN = rom(0x28, 0x0000_0123_4567)
FILES = script(talk(READ_ROM, back=ID), talk(MATCH_ROM, *ID, 0x44), talk(SKIP_ROM, 0xBE, back=[0x91, 0x01]))
DECODE, MORE = decode(""), ["-A", "onewire_network"]
WANT = ["Reset/presence: true", "ROM command: 0x33 'Read ROM'", f"ROM: {SHOWN}", "Reset/presence: true", "ROM command: 0x55 'Match ROM'", f"ROM: {SHOWN}",
        "Data: 0x44", "Reset/presence: true", "ROM command: 0xcc 'Skip ROM'", "Data: 0xbe", "Data: 0x91", "Data: 0x01"]
