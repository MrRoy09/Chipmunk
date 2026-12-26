"""nRF24L01+ radio on SPI: the chip sets it up, queues a packet, reads the status and a received packet."""
from spi_script import *  # noqa: F403

c, FLAGS = setup()
S = 0x0E  # the status it gives with every first byte
FILES = script(send(0x20, 0x0B, back=[S, 0]), send(0x25, 0x4C, back=[S, 0]), send(0x30, 0xE7, 0xD3, 0xF0, 0x35, 0x77, back=[S, 0, 0, 0, 0, 0]),
               send(0x00, 0xFF, back=[S, 0x0B]), send(0xA0, *b"ping", back=[S, 0, 0, 0, 0]), send(0xFF, back=[0x40]),
               send(0x61, *[0xFF] * 4, back=[0x40, *b"pong"]), send(0xE2, back=[S]))
DECODE, MORE = decode("nrf24l01"), ["-A", "nrf24l01"]
WANT = ['STATUS = "0E"', 'Cmd W_REGISTER: CONFIG = "0B"', 'Cmd W_REGISTER: RF_CH = "4C"', 'Cmd W_REGISTER: TX_ADDR = "7735F0D3E7"',
        'Cmd R_REGISTER "CONFIG"', 'Reg CONFIG = "0B"', "Cmd W_TX_PAYLOAD", 'TX payload = "ping"', "Cmd NOP", 'Reg STATUS = "40"',
        "Cmd R_RX_PAYLOAD", 'RX payload = "pong"', "Cmd FLUSH_RX"]
