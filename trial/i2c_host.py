"""An I2C controller that can start again without a stop: test/fabric_config.py's, with two more states.

380 kHz, lane 2, SCL pin4, SDA pin5. Queue address*2 and the data (to read: address*2+1, then
one FF for each byte wanted), then GO 2. When the bytes are out, or nobody answered, the chip
holds SCL low and waits. GO 2 with more bytes queued makes a new start, with no stop before
it; GO 2 with nothing queued makes the stop. RX FIFO 2 gets every byte on the wire.
"""
from fit import Draft, fit


def controller(half=79):
    """half: half a period of SCL, in clocks. 79 is 380 kHz, 300 is 100 kHz."""
    c = Draft()
    # FSM outputs: 0 SDA level, 1 SDA from SHR, 2 SCL level, 3 SCL running
    # 0 and 1 together: SDA low while TX FIFO 2 has more, else let go (the answer to a read)
    # 1 and 2 together: this byte is the address
    c.cnt(6, period=half - 1, start="go2", en=1)
    c.cnt(7, period=7, start="go2", en="glue14")
    c.fsm(2, ["go2", "cnt6", "glue13", "cnt7", "glue15", "glue19", "txempty2"], {
        "idle":    ("go2", "start a", 0b0101),
        "start a": ("cnt6", "start b", 0b0100),
        "start b": ("cnt6", "address", 0b0000),
        "address": ("cnt7", "ack", 0b1110),
        "byte":    ("cnt7", "glue19", "answer", "ack", 0b1010),
        "ack":     ("glue13", "glue15", "byte", "hold", 0b1001),
        "answer":  ("glue13", "glue15", "byte", "hold", 0b1011),
        "hold":    ("go2", "txempty2", "stop a", "again", 0b0001),   # SCL low, SDA let go
        "again":   ("cnt6", "start a", 0b0101),                      # both high, then a start
        "stop a":  ("cnt6", "stop b", 0b0000),
        "stop b":  ("cnt6", "idle", 0b0100),
    })
    c.glue(12, lambda run, lvl, tick, scl: scl ^ tick if run else lvl, "fsm2.3", "fsm2.2", "cnt6", "glue12")  # SCL
    c.glue(13, lambda tick, scl: tick & scl, "cnt6", "glue12")                                       # SCL falling
    c.glue(14, lambda tick, scl, data, lvl: tick & scl & data & (1 ^ lvl), "cnt6", "glue12", "fsm2.1", "fsm2.0")  # shift
    c.glue(15, lambda sda, empty: (1 ^ sda) & (1 ^ empty), "pin5.level", "txempty2")               # answered, more
    c.glue(16, lambda f, ok, shift, lvl: f & ok & (1 ^ shift) & (1 ^ lvl), "glue13", "glue15", "glue14", "fsm2.2")  # load
    c.glue(17, lambda data, bit, lvl, empty: (empty if lvl else bit) if data else lvl,
           "fsm2.1", "shr2", "fsm2.0", "txempty2")                                                 # SDA
    c.glue(19, lambda data, addr, sda, y: sda if data & addr else y, "fsm2.1", "fsm2.2", "pin5.level", "glue19")
    # Save the byte 1.5 half periods into the 9th clock, and only there: while it holds, SCL does not move.
    c.glue(18, lambda lvl, run: lvl & run, "fsm2.0", "fsm2.3")
    c.cnt(9, period=half * 3 // 2, start="glue13", en="glue18")
    c.shr(2, load="glue16", shift="glue14", din="pin5.level", push="cnt9")
    c.pin(4, out="glue12", oe=1, open_drain=1)
    c.pin(5, out="glue17", oe=1, open_drain=1)
    return fit(c)
