"""TCA6408A, 8 more pins on I2C: the chip sets directions and outputs and reads the inputs."""
from i2c_script import *  # noqa: F403

FILES = script(write(0x20, 3, 0xF0), STOP, write(0x20, 1, 0x05), STOP, write(0x20, 2, 0x80), STOP,
               write(0x20, 0), read(0x20, 0xA5), STOP)
DECODE, MORE = decode("tca6408a"), ["-A", "tca6408a"]
WANT = ["Configuration register", "Configuration: F0", "Output port", "Outputs set: 05",
        "Polarity inversion register", "Polarity inverted: 80", "Input port", "State of inputs: A5"]
