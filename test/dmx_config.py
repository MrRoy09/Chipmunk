"""DMX512 stage lighting out on pin0, lane 0, for dmx_tb.sv. Pin0 drives an RS-485 transceiver.

For each packet: go0 first, then push the start code (0) and the levels. go sends the
break (132 us low) and the mark after it (44 us high); bytes wait for that to end. A gap
between bytes is allowed, so the host may be late. Let the last byte finish (44 us)
before the next go.

250 kbaud, 8 data bits, lowest first, 2 stop bits: 11 bits to a byte. The byte counter
runs all the time and also times the break: three bytes long.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

c = Config()
c.cnt(0, period=239, start="go0", en=1)          # bit time
c.cnt(1, period=10, start="go0", en="cnt0")      # byte time
# FSM outputs: 0 hold the wire low, 1 bytes may start
c.fsm(0, ["go0", "cnt1"], {
    "send":    ("go0", "break 1", 0b10),
    "break 1": ("cnt1", "break 2", 0b01),
    "break 2": ("cnt1", "break 3", 0b01),
    "break 3": ("cnt1", "mark", 0b01),
    "mark":    ("cnt1", "send", 0b10),
})
c.glue(0, lambda tick, e, may: tick & (1 ^ e) & may, "cnt1", "txempty0", "fsm0.1")   # load
c.glue(1, lambda d, low: d & (1 ^ low), "shr0", "fsm0.0")                            # the wire
c.shr(0, lsb_first=1, start_bit=1, load="glue0", shift="cnt0", din=1)
c.pin(0, out="glue1", oe=1, idle_high=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
