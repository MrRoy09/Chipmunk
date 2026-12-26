"""I2C: the chip is the controller. A write, a write and a read joined by a repeated start, and a stop after each."""
from i2c_script import *  # noqa: F403

FILES = script(write(0x50, 0x10, 0xDE, 0xAD), STOP, write(0x50, 0x10), read(0x50, 0xDE, 0xAD), STOP)
DECODE, MORE = "i2c:scl=4:sda=5", ["-A", "i2c=addr-data"]
WANT = ["Start", "Address write: 50", "ACK", "Data write: 10", "ACK", "Data write: DE", "ACK", "Data write: AD", "ACK", "Stop",
        "Start", "Address write: 50", "ACK", "Data write: 10", "ACK", "Start repeat", "Address read: 50", "ACK",
        "Data read: DE", "ACK", "Data read: AD", "NACK", "Stop"]
