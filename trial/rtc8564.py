"""RTC-8564, a clock on I2C: the chip sets the time and reads it back after a repeated start."""
from i2c_script import *  # noqa: F403

CLOCK = 0x51
TIME = [0x56, 0x34, 0x12, 0x26, 0x06, 0x12, 0x26]  # BCD: 12:34:56, day 26, weekday 6, month 12, year 26
FILES = script(write(CLOCK, 2, *TIME), STOP, write(CLOCK, 2), read(CLOCK, *TIME), STOP)
DECODE, MORE = decode("rtc8564"), ["-A", "rtc8564"]
FIELDS = ["Second: 56", "Minute: 34", "Hour: 12", "Day: 26", "Weekday: 6", "Month: 12", "Year: 26"]
WANT = ["Write register 02: 56", *FIELDS, "Write date/time: 26.12.26 12:34:56",
        "Read register 02: 56", *FIELDS, "Read date/time: 26.12.26 12:34:56"]
