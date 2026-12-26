"""Scripts for trial/i2c_script_tb.sv: an I2C device's messages, for the controller of trial/i2c_host.py."""
import i2c_host

c = i2c_host.controller()
slow = i2c_host.controller(300)  # 100 kHz, for SMBus and monitor cables
BENCH = "i2c_script"
RATE = 6_000_000
STOP = [0]


def write(device, *data):
    """A start, the address and the bytes. No stop."""
    part = [device << 1, *data]
    return [len(part), *part, *part]


def read(device, *answer):
    """A start, the address, and as many bytes read as the device has in its answer."""
    first = device << 1 | 1
    return [1 + len(answer), first, *[0xFF] * len(answer), first, *answer]


def script(*parts):
    return {"script": [n for part in parts for n in part] + [0xFFFF]}


def decode(name, options=""):
    return f"i2c:scl=4:sda=5,{name}{options}"
