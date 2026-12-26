"""Nintendo Nunchuk on I2C: the chip starts it and reads stick, accelerometer and buttons.

The read comes straight after the start-up message. Most programs write a 00 before each later
read; the decoder calls that a start-up message of the wrong length, so the test has one read.
"""
from i2c_script import *  # noqa: F403

X, Y, AX, AY, AZ = 0x7E, 0x83, 0x201, 0x1FE, 0x2B7
Z_UP, C_UP = 0, 1  # the buttons read 0 while pressed
DATA = [X, Y, AX >> 2, AY >> 2, AZ >> 2, (AZ & 3) << 6 | (AY & 3) << 4 | (AX & 3) << 2 | C_UP << 1 | Z_UP]
FILES = script(write(0x52, 0x40, 0x00), STOP, read(0x52, *DATA), STOP)
DECODE, MORE = decode("nunchuk"), ["-A", "nunchuk"]
WANT = ["Nunchuk write: 0x40", "Nunchuk write: 0x00", "Initialize Nunchuk", "Analog stick X position: 0x7E",
        "Analog stick Y position: 0x83", "Z: pressed", "C: not pressed",
        f"Analog stick: {X}/{Y}, accelerometer: {AX}/{AY}/{AZ}, Z: pressed, C: not pressed"]
