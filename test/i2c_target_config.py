"""I2C target, up to 400 kHz, lane 0, for i2c_target_tb.sv. SCL pin1, SDA pin2.

It answers to one address. RX FIFO 0 gets the bytes written to it, without the address. A
read takes bytes from TX FIFO 0: queue them beforehand, with an
empty queue it sends junk. It never stretches the clock, so a full RX FIFO loses bytes although
they were acknowledged. Repeated start works.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402



def target(address, link=None):
    if not 0 <= address < 128:
        raise ValueError("an address has 7 bits")
    c = Config()
    # FSM outputs: 0 a byte comes in, 1 pull SDA low, 2 a byte goes out, 3 a byte may start next.
    # 1 and 2 together: let go for the controller's answer.
    rows = {"idle": ("glue5", "bit 6", 0)}
    for i in range(6, -1, -1):  # one state per address bit
        on = f"bit {i - 1}" if i else "read?"
        rows[f"bit {i}"] = ("pin1.rise", "pin2.level", *((on, "idle") if address >> i & 1 else ("idle", on)), 0)
    rows |= {
        "read?":   ("pin1.rise", "answer", 0),
        "answer":  ("pin1.fall", "answer 2", 0),
        "answer 2": ("pin1.fall", "glue1", "out", "in", 0b1010),
        "in":      ("glue11", "glue2", "answer", "again?", 0b0001),
        "again?":  ("glue7", "pin2.level", "idle", "bit 6", 0),      # stop, or a new start
        "out":     ("glue2", "heard?", 0b0100),
        "heard?":  ("pin1.rise", "pin2.level", "idle", "more", 0b0110),
        "more":    ("pin1.fall", "out", 0b1000),
    }
    c.fsm(0, ["glue5", "pin1.rise", "pin1.fall", "pin2.level", "glue11", "glue2", "glue1", "glue7"], rows)
    c.cnt(0, period=7, start="glue7", en="glue3")
    c.glue(5, lambda fall, scl: fall & scl, "pin2.fall", "pin1.level")                        # start
    c.glue(10, lambda fall, rise, scl: (fall | rise) & scl, "pin2.fall", "pin2.rise", "pin1.level")  # start or stop
    c.glue(11, lambda done, other: done | other, "cnt0", "glue10")                             # a byte, start or stop
    c.glue(2, lambda done: done, "cnt0")                                                      # a byte
    c.glue(8, lambda i: i, "fsm0.0")
    c.glue(7, lambda i, o: 1 ^ (i | o), "glue8", "fsm0.2")                                   # no byte now
    c.glue(3, lambda i, none, rise, fall: rise if i else fall & (1 ^ none),
           "glue8", "glue7", "pin1.rise", "pin1.fall")                                       # shift
    c.glue(4, lambda fall, next, read, e: fall & next & read & (1 ^ e), "pin1.fall", "fsm0.3", "glue1", "txempty0")  # load
    c.glue(0, lambda none, pull, next: (1 ^ none) | pull | next, "glue7", "fsm0.1", "fsm0.3")  # past the address
    c.glue(1, lambda rise, sda, busy, y: sda if rise & (1 ^ busy) else y,
           "pin1.rise", "pin2.level", "glue0", "glue1")                                       # the last address bit: a read
    c.glue(6, lambda done, i: done & i, "cnt0", "fsm0.0")                                     # save
    c.glue(9, lambda pull, out, d: (pull | d) if out else 1 ^ pull, "fsm0.1", "fsm0.2", "shr0")  # SDA
    c.shr(0, load="glue4", shift="glue3", din="pin2.level", push="glue6", link=link)
    c.pin(2, out="glue9", oe=1, open_drain=1)
    return c


c = target(0x42)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
