"""DHT22 (AM2302) or DHT11 temperature and humidity sensor on pin0, lane 0, for dht22_tb.sv.
The wire needs its usual pull-up resistor of about 5 kohm.

go0 asks for a reading: 19 ms low, which both kinds accept (the DHT11 needs 18, the DHT22
allows 20). About 5 ms after that RX FIFO 0 has 5 bytes for parse(). None: no sensor.
Ask at most every 2 s.

Every bit is a low and then a high, 27 us long for a 0 and 70 us for a 1, so look at the
wire 45 us after it rises. That finds two extra bits first, when we let go and when the
sensor answers; the byte counter starts at -2 to leave them out.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

LOOK = 45 * 60  # clocks


def parse(data, dht11=False):
    """(humidity in %, temperature in C), or ValueError."""
    if len(data) != 5 or sum(data[:4]) & 0xFF != data[4]:
        raise ValueError("damaged reading")
    if dht11:
        return data[0] + data[1] / 10, data[2] + data[3] / 10
    t = ((data[2] & 0x7F) << 8 | data[3]) / 10
    return (data[0] << 8 | data[1]) / 10, -t if data[2] & 0x80 else t


assert parse([0x02, 0x8C, 0x01, 0x5F, 0xEE]) == (65.2, 35.1)  # from the datasheet
assert parse([0x02, 0x8C, 0x80, 0x65, 0x73]) == (65.2, -10.1)

c = Config()
c.cnt(0, period=LOOK - 1, start="pin0.rise", en=1)
c.cnt(1, period=7, start_value=65534, start="go0", en="glue2")           # 8 bits
c.cnt(2, period=59999, start="go0", en=1)                                # 1 ms
c.cnt(3, period=18, start="go0", en="cnt2")                              # 19 ms
c.glue(4, lambda go, y, done: go | y & (1 ^ done), "go0", "glue4", "cnt3")          # pull low
c.glue(1, lambda rise, y, tick: rise | y & (1 ^ tick), "pin0.rise", "glue1", "cnt0")  # look once per rise
c.glue(2, lambda tick, y: tick & y, "cnt0", "glue1")                     # shift
c.glue(3, lambda done: done, "cnt1")                                     # save
c.shr(0, shift="glue2", din="pin0.level", push="glue3")
c.pin(0, out=0, oe="glue4")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
