"""JTAG controller, 5 MHz, lanes 0 and 1, for jtag_tb.sv.
TCK pin0, TDI pin1, TDO in1, TMS pin2.

Every clock needs a TMS and a TDI bit, lowest bit first. Queue the TMS bytes in lane 1 and
the TDI bytes in lane 0, then go0. RX FIFO 0 gets what came back on TDO, bit for bit. It
stops when either queue runs empty and goes on at the next go, so any length works. The
clock only runs in whole bytes: fill up with TMS 0 in Run-Test/Idle, where it does nothing.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402



def scan(bits, value=0, instruction=False, reset=False):
    """Shift a register of this many bits. (TMS bytes, TDI bytes, where TDO starts); see answer().
    Starts and ends in Run-Test/Idle; reset gets there from any state."""
    tms = [1] * 5 + [0] if reset else []
    tms += [1, 1, 0, 0] if instruction else [1, 0, 0]
    start = len(tms)
    tms += [0] * (bits - 1) + [1, 1, 0]
    tms += [0] * (-len(tms) % 8)

    def packed(n):
        return list(n.to_bytes(len(tms) // 8, "little"))
    return packed(sum(b << i for i, b in enumerate(tms))), packed(value << start), start


def answer(data, start, bits):
    return int.from_bytes(data, "little") >> start & (1 << bits) - 1


c = Config()
c.cnt(0, period=5, start="go0", en="glue2")
c.cnt(3, period=7, start="go0", en="glue1")
c.glue(0, lambda tick, tck: tck ^ tick, "cnt0", "glue0")                              # TCK
c.glue(1, lambda tick, tck: tick & tck, "cnt0", "glue0")                              # shift
c.glue(5, lambda a, b: a | b, "txempty0", "txempty1")                                 # a queue is empty
c.glue(2, lambda y, go, done, e: (1 ^ e) if go | done else y, "glue2", "go0", "cnt3", "glue5")  # busy
c.glue(3, lambda go, done, e: (go | done) & (1 ^ e), "go0", "cnt3", "glue5")          # load both
c.glue(4, lambda done: done, "cnt3")                                                  # save
c.shr(0, lsb_first=1, load="glue3", shift="glue1", din="in1.level", push="glue4")
c.shr(1, lsb_first=1, load="glue3", shift="glue1")
c.pin(0, out="glue0", oe=1)
c.pin(1, out="shr0", oe=1)
c.pin(2, out="shr1", oe=1, idle_high=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
