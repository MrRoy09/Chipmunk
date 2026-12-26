"""ENC28J60 Ethernet chip on SPI: reset, a bank chosen, registers written and read, its buffer written and read."""
from spi_script import *  # noqa: F403

c, FLAGS = setup()
RCR, RBM, WCR, WBM, BFS, BFC, SRC, ECON1 = 0x00, 0x3A, 0x40, 0x7A, 0x80, 0xA0, 0xFF, 0x1F
FILES = script(send(SRC), wait(50), send(WCR | ECON1, 0x00), send(WCR | 0x02, 0x34), send(RCR | 0x02, 0xFF, back=[0x34]), send(WBM, 0xC0, 0xFF, 0xEE),
               send(RBM, 0xFF, 0xFF, 0xFF, back=[0xC0, 0xFF, 0xEE]), send(WCR | ECON1, 0x02), send(WCR | 0x00, 0x0D), send(RCR | 0x00, 0xFF, 0xFF, back=[0x0D]),
               send(BFS | ECON1, 0x04), send(BFC | ECON1, 0x04))
DECODE, MORE = decode("enc28j60"), ["-A", "enc28j60"]
WANT = ["System Reset Command", "Write Control Register", "Reg ECON1", "Data 0x00", "Write Control Register", "Reg EWRPTL", "Data 0x34",
        "Read Control Register", "Reg EWRPTL", "Data 0x34", "Write Buffer Memory: Length 3", "Data 0xC0", "Data 0xFF", "Data 0xEE",
        "Read Buffer Memory: Length 3", "Data 0xC0", "Data 0xFF", "Data 0xEE", "Reg ECON1", "Data 0x02", "Reg MACON1", "Data 0x0D",
        "Read Control Register", "Reg MACON1", "Dummy Byte", "Data 0x0D", "Bit Field Set", "Reg ECON1", "Data 0b00000100", "Bit Field Clear", "Data 0b00000100"]
