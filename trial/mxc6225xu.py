"""MXC6225XU, a tilt sensor on I2C: the chip is the controller, the testbench the sensor.

trial/i2c_host.py: reading a register needs a new start with no stop before it, which the
repository's controller could not do. What the bytes mean is the sensor's affair.
"""
import i2c_host

c = i2c_host.controller()
SENSOR = 0x15
SETUP = [SENSOR * 2, 0x03, 0x45]             # shake mode 1, threshold 0.5 g, counts 32 and 32
POINT, READ = [SENSOR * 2, 0x00], [SENSOR * 2 + 1, 0xFF, 0xFF, 0xFF]
XOUT, YOUT, STATUS = 37, 200, 0x95
FILES = {"bytes": [len(SETUP), *SETUP, len(POINT), *POINT, len(READ), *READ, XOUT, YOUT, STATUS]}
RATE = 6_000_000
DECODE = "i2c:scl=4:sda=5,mxc6225xu"
MORE = ["-A", "mxc6225xu"]
WANT = ["SHM = 1: Set shake mode to 1", "Set shake threshold to 0.5g", "Set shake count to 32 readings",
        "XOUT: 37", "YOUT: 200", "INT = 1", "TILT = 1", "ORI[1:0] = 1: rotated 90 degrees clockwise"]
