"""RFM12 radio on SPI: the chip sets band, power, rate and receiver, sends a byte, reads the status and a received byte.

No frequency command: this version of the decoder looks for a third byte in it and crashes. The radio starts at 434 MHz.
"""
from spi_script import *  # noqa: F403

c, FLAGS = setup(half=15)  # 2 MHz


def cmd(word, back=0):
    return send(*word.to_bytes(2, "big"), back=list(back.to_bytes(2, "big")))


FILES = script(cmd(0x80D7), cmd(0x8239), cmd(0xC647), cmd(0x94A0), cmd(0xB8AA), cmd(0x0000, 0x8000), cmd(0x82D9), cmd(0x0000, 0x8000), cmd(0xB000, 0x005A))
DECODE, MORE = decode("rfm12"), ["-A", "rfm12"]
WANT = ["Configuration command", "Power management", "Data rate command", "Receiver control command", "Bandwidth: 134kHz",
        "Transmitter register command", "Data: 170", "Status read command", "Transmit register ready", "Power management", "Status read command", "Received data in FIFO", "FIFO read command", "Data: 5A"]
