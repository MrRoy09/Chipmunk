"""DS1307, a clock on I2C: the chip sets the time and reads it back; the testbench is the clock.

The controller of trial/i2c_host.py. The time is in BCD, which is the host's work.
"""
import i2c_host

c = i2c_host.controller()
CLOCK = 0x68


def bcd(n):
    return n // 10 << 4 | n % 10


TIME = [bcd(n) for n in (56, 34, 12, 6, 25, 12, 26)]  # 12:34:56 on Friday 25.12.2026: seconds first; day 6 of a week that starts on Sunday
SET, POINT, READ = [CLOCK * 2, 0, *TIME], [CLOCK * 2, 0], [CLOCK * 2 + 1] + [0xFF] * 7
FILES = {"bytes": [len(SET), *SET, len(POINT), *POINT, len(READ), *READ, *TIME]}
RATE = 6_000_000
DECODE = "i2c:scl=4:sda=5,ds1307"
MORE = ["-A", "ds1307"]
WANT = ["Clock halt: 0", "Second: 56", "Minute: 34", "Weekday: Friday", "Written date/time: Friday, 25.12.2026 12:34:56",
        "Second: 56", "Minute: 34", "Read date/time: Friday, 25.12.2026 12:34:56"]
