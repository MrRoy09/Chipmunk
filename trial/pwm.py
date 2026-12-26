"""PWM, 20 kHz: the chip gives 25%, then 60%, then 5%. The host writes the length once and the wave goes on by
itself; as test/servo_config.py, but in clocks instead of microseconds."""
from chipmunk import Config, address

PERIOD = 3000


def duty(clocks):
    start = 65536 - clocks
    a = address("cnt", 2)
    return [(a + 2, start & 255), (a + 3, start >> 8)]


c = Config()
c.cnt(0, period=PERIOD - 1, en=1)
c.cnt(2, period=65535, start_value=65536 - 750, start="glue0", en=1)
c.glue(0, lambda t: t, "cnt0")
c.glue(2, lambda start, y, end: start | y & (1 ^ end), "glue0", "glue2", "cnt2")
c.pin(0, out="glue2", oe=1)
FILES = {"script": [n for d in (1800, 150) for a, v in duty(d) for n in (a, v)]}
RATE = 60_000_000
DECODE = "pwm:data=0"
WANT = ["25.0", "50.0 ", "25.0", "60.0", "50.0 ", "60.0", "5.0", "50.0 ", "5.0"]
