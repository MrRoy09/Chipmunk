"""Programming an AVR over SPI: the chip holds RESET low (the level on out0), waits 20 ms, turns programming on,
reads the signature and the fuses, and erases the part. The testbench is an ATmega168."""
from spi_script import *  # noqa: F403

c, FLAGS = setup(half=150)  # 200 kHz: under a quarter of the 1 MHz a new part runs at
STEPS = [([0xAC, 0x53, 0, 0], 0), ([0x30, 0, 0, 0], 0x1E), ([0x30, 0, 1, 0], 0x94), ([0x30, 0, 2, 0], 0x06), ([0x50, 0, 0, 0], 0x62),
         ([0x58, 0x08, 0, 0], 0xDF), ([0x50, 0x08, 0, 0], 0xF9), ([0xAC, 0x80, 0, 0], 0)]
parts, last = [], 0xFF
for sent, value in STEPS:  # the part sends each byte back a byte later, and its answer in the fourth
    parts.append(send(*sent, back=[last, sent[0], sent[1], value]))
    last = sent[3]
FILES = script(TURN, wait(100), TURN, wait(20000), *parts, wait(9000), TURN)
RATE = 6_000_000
DECODE, MORE = "spi:clk=0:mosi=1:miso=3,avr_isp", ["-A", "avr_isp"]  # no chip select: RESET has that part
WANT = ["Programming enable", "Vendor code: 0x1e (Atmel)", "Part family / memory size: 0x94", "Part number: 0x06", "Device: Atmel ATmega168",
        "Read fuse bits: 0x62", "Read fuse high bits: 0xdf", "Read extended fuse bits: 0xf9", "Chip erase"]
