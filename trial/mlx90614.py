"""MLX90614 infrared thermometer on SMBus: the chip asks for RAM 07 and reads low byte, high byte, PEC.

What the data sheet has for a read: write the command, start again, read three bytes.
"""
from i2c_script import *  # noqa: F403
from i2c_script import slow as c  # noqa: F401


def pec(*data):
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = crc << 1 & 0xFF ^ (7 if crc & 0x80 else 0)
    return crc


assert pec(0xB4, 0x07, 0xB5, 0xD2, 0x3A) == 0x30  # the data sheet's example
KELVIN = 0x3AD2  # in 0.02 K: 301.16 K, 28.01 C
FILES = script(write(0x5A, 7), read(0x5A, 0xD2, 0x3A, 0x30), STOP, write(0x5A, 7), read(0x5A, 0xD2, 0x3A, 0x30), STOP)
DECODE, MORE = decode("mlx90614"), []
WANT = ["Temperature: 28.01 °C", "Temperature: 301.16 K"]
