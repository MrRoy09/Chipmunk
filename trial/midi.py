"""MIDI, 31250 baud: the chip plays notes, turns a wheel, picks an instrument, sends a system message and keeps time."""
from uart_script import *  # noqa: F403

c, FLAGS = setup(31250)
FILES = script(([0x90, 60, 100, 0x80, 60, 64], []), ([0xC1, 24, 0xE1, 0x00, 0x50, 0xB1, 7, 90], []), ([0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7, 0xF8], [0x92, 64, 1]))
RATE = 1_000_000
DECODE, MORE = decode(31250, "midi"), ["-A", "midi"]
WANT = ["Channel 1: note on (note = 60 'C4', velocity = 100)", "Channel 1: note off (note = 60 'C4', velocity = 64)", "Channel 2: program change",
        "Channel 2: pitch", "Channel 2: control change", "volume", "system exclusive: for 'Universal Non-Realtime'", "System Realtime: timing clock", "Channel 3: note on (note = 64 'E4', velocity = 1)"]
