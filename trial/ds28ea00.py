"""DS28EA00 thermometer on 1-Wire: the chip starts a measurement, waits for it and reads the scratchpad."""
from onewire_script import *  # noqa: F403

ID, SHOWN = rom(0x42, 0x0000_0077_1234)
PAD = [0x91, 0x01, 0x4B, 0x46, 0x7F, 0xFF, 0x0F, 0x10]  # 25.0625 C
FILES = script(talk(MATCH_ROM, *ID, 0x44, back=[0x00, 0x00, 0xFF]), talk(MATCH_ROM, *ID, 0xBE, back=[*PAD, crc8(PAD)]))
DECODE, MORE = decode("ds28ea00"), ["-A", "ds28ea00"]
WANT = [f"ROM: {SHOWN}", "Function command: 0x44 'Convert temperature'", "Temperature conversion status: 0x00", "Temperature conversion status: 0xff",
        "Reset/presence: true", f"ROM: {SHOWN}", "Function command: 0xbe 'Read scratchpad'", *[f"Scratchpad data: 0x{b:02x}" for b in [*PAD, crc8(PAD)]]]
