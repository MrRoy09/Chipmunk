"""PCA9571, 8 outputs on I2C: the chip sets them twice and reads them back."""
from i2c_script import *  # noqa: F403

FILES = script(write(0x25, 0x5A), STOP, read(0x25, 0x5A), STOP, write(0x25, 0x81, 0x7E), read(0x25, 0x7E), STOP)
DECODE, MORE = decode("pca9571"), ["-A", "pca9571"]
WANT = ["Outputs set: 5A", "Outputs read: 5A", "Outputs set: 81", "Outputs set: 7E", "Outputs read: 7E"]
