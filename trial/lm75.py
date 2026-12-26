"""LM75 thermometer on I2C: the chip reads the temperature twice. The device's pointer is at the
temperature after power-on, so a plain read gives it (the decoder does not follow the pointer)."""
from i2c_script import *  # noqa: F403

FILES = script(read(0x48, 0x19, 0x80), STOP, read(0x4F, 0x07, 0x00), STOP)
DECODE, MORE = decode("lm75"), ["-A", "lm75"]
WANT = ["Temperature: 25.5 °C", "298.6 K", "Temperature: 7.0 °C", "280.1 K"]
