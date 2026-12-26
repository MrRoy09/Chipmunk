"""Qi wireless power: the chip is the phone on a charging pad, 2 kbit/s. It says how strong the field is, who it
is, what it wants, and then how far off the power is. host/waves.py has the code."""
import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, waves.QI_CELL, rest=0)
PACKETS = [(0x01, [180]), (0x71, [0x12, 0x00, 0x5A, 0x01, 0x23, 0x45, 0x67]), (0x51, [0x0A, 0, 0, 0x25, 0]), (0x03, [0xFB]), (0x04, [100])]
BENCH, FLAGS = "player", ["+low"]
FILES = {"bytes": waves.pack([v for h, m in PACKETS for v in waves.qi(h, m) + [0] * 20], 0)}
RATE = 100_000
DECODE = "qi:qi=0"
ALLOW = ["qi-1: Control Error: -5"]  # the name of a message: how far off the power is
WANT = [w for t in ("Signal Strength: 180", "Identification: Version = 1.2, Manufacturer = 005a, Device = 01234567",
                    "Configuration: Power Class = 0, Maximum Power = 10", "Control Error: -5", "Received Power: 100") for w in (t, "Checksum OK")]
