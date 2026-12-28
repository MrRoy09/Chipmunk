"""Example hand-in: test/dht22_config.py, with its times as a function of the scale."""
from chipmunk import Config

SCALE = 4
WIRES = {"sda": "p0"}


def settings(scale):
    c = Config()
    c.cnt(0, period=45 * 60 // scale - 1, start="pin0.rise", en=1)           # look 45 us after a rise
    c.cnt(1, period=7, start_value=65534, start="go0", en="glue2")           # 8 bits, after 2 that are none
    c.cnt(2, period=60000 // scale - 1, start="go0", en=1)                   # 1 ms
    c.cnt(3, period=18, start="go0", en="cnt2")                              # 19 ms
    c.glue(4, lambda go, y, done: go | y & (1 ^ done), "go0", "glue4", "cnt3")          # pull low
    c.glue(1, lambda rise, y, tick: rise | y & (1 ^ tick), "pin0.rise", "glue1", "cnt0")  # look once per rise
    c.glue(2, lambda tick, y: tick & y, "cnt0", "glue1")                     # shift
    c.shr(0, shift="glue2", din="pin0.level", push="cnt1")
    c.pin(0, out=0, oe="glue4")
    return c


c, REAL = settings(SCALE), settings(1)


async def host(h, message):
    await h.go(0)
    await h.wait(0.030)
    return await h.read(0, 5)
