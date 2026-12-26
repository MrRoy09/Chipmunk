"""ATSHA204A, a crypto chip on I2C: the chip reads 4 bytes of its configuration, then asks for a random number."""
from i2c_script import *  # noqa: F403


def crc(data):
    """CRC-16, polynomial 8005, each byte's low bit first; low byte first on the wire."""
    r = 0
    for b in data:
        for i in range(8):
            r = r << 1 & 0xFFFF ^ (0x8005 if (r >> 15) ^ (b >> i & 1) else 0)
    return [r & 0xFF, r >> 8]


def packet(*data):
    body = [len(data) + 3, *data]
    return body + crc(body)


assert packet(0x11) == [0x04, 0x11, 0x33, 0x43]  # what the real part says after it wakes
SN, RANDOM = [0x01, 0x23, 0x6B, 0x4D], [n * 7 + 3 & 0xFF for n in range(32)]
READ, ASK = packet(0x02, 0x00, 0x00, 0x00), packet(0x1B, 0x00, 0x00, 0x00)
FILES = script(read(0x64, *packet(0x11)), STOP, write(0x64, 3, *READ), STOP, read(0x64, *packet(*SN)), STOP,
               write(0x64, 3, *ASK), STOP, read(0x64, *packet(*RANDOM)), STOP, write(0x64, 2), STOP)
DECODE, MORE = decode("atsha204a"), ["-A", "atsha204a"]


def hexes(data):
    return " ".join(f"{b:02x}" for b in data)


def shown(data):
    return "CRC: {:02X} {:02X}".format(*data[-2:])


WANT = ["Count: 4", "Word addr: COMMAND", "Count: 7", "Opcode: Read", "Zone: CONFIG, Length: 4 bytes", "Address: 00 00", shown(READ),
        "Count: 7", "Data: " + hexes(SN), shown(packet(*SN)),
        "Word addr: COMMAND", "Opcode: Random", "Mode: 00", "Zero: 00 00", shown(ASK),
        "Count: 35", "Data: " + hexes(RANDOM), shown(packet(*RANDOM)), "Word addr: IDLE"]
