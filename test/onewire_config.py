"""1-Wire controller (DS18B20 thermometer) on pin0, lane 0, for onewire_tb.sv.
The wire needs its usual pull-up resistor of about 5 kohm.

Queue the bytes, then go0: it sends a reset, waits for a sensor to answer, then
sends the queue, lowest bit first. Queue 0xFF for each byte to read. RX FIFO 0
gets every byte on the wire, our own included. An empty TX FIFO ends it.
No sensor: nothing is sent, so the queue stays full and RX empty; clear TX.

Everything runs on one grid of T = 6.7 us, 11 T to a bit:
  0      pull low
  1 T    let go for a 1, keep holding for a 0
  2 T    look at the wire (13.4 us, the limit is 15)
  10 T   let go (67 us). After a reset, look for the sensor here (60 to 75 us)
  11 T   next bit
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

T = 402  # clocks

c = Config()
c.cnt(0, period=T - 1, start="go0", en=1)                    # T
c.cnt(1, period=10, start_value=1, start="go0", en="cnt0")   # ticks at 10 T of every bit
c.cnt(2, period=7 * 11 * T - 1, start="go0", en=1)           # 516 us, a whole number of bits so the grid stays lined up
c.cnt(3, period=7, start="go0", en="glue0")                  # 8 bits
# FSM outputs: 0 let go, 1 the bit decides, 2 about to start the first byte, 3 looking
c.fsm(0, ["go0", "cnt0", "cnt1", "cnt2", "pin0.level", "txempty0", "glue3"], {
    "idle":    ("go0", "reset", 0b0001),
    "reset":   ("cnt2", "listen", 0b0000),
    "listen":  ("cnt1", "pin0.level", "idle", "settle", 0b0001),
    "settle":  ("cnt2", "txempty0", "idle", "low", 0b0101),
    "low":     ("cnt0", "look", 0b0000),
    "look":    ("cnt0", "hold", 0b1010),
    "hold":    ("cnt1", "recover", 0b0010),
    "recover": ("cnt0", "glue3", "idle", "low", 0b0001),
})
c.glue(0, lambda tick, bit: tick & bit, "cnt1", "fsm0.1")                                # shift
c.glue(1, lambda done, t, first, e: (done | t & first) & (1 ^ e),
       "cnt3", "cnt2", "fsm0.2", "txempty0")                                             # load
c.glue(2, lambda look, wire, y: wire if look else y, "fsm0.3", "pin0.level", "glue2")    # what we saw
c.glue(3, lambda done, e, last, bit: (done & e | last) & (1 ^ bit),
       "cnt3", "txempty0", "glue3", "fsm0.1")                                            # that was the last bit
c.glue(4, lambda bit, d, lvl: d if bit else lvl, "fsm0.1", "shr0", "fsm0.0")             # the wire
c.glue(5, lambda done: done, "cnt3")                                                     # save
c.shr(0, lsb_first=1, load="glue1", shift="glue0", din="glue2", push="glue5")
c.pin(0, out="glue4", oe=1, open_drain=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
