"""Quadrature encoder (motor shaft, rotary knob) on pin0 and pin1, lane 0, for
quadrature_tb.sv.

RX FIFO 0 gets one byte per step, 4 steps to a full cycle. Bit 0 is the direction: 1 when A
(pin0) leads. The other bits are the 7 steps before, so after a full FIFO the host still
knows the last 15. Contacts that bounce give steps back and forth, which add up to none.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402



def moved(data):
    return sum(1 if b & 1 else -1 for b in data)


c = Config()
c.glue(0, lambda a, b, d, e: a | b | d | e, "pin0.rise", "pin0.fall", "pin1.rise", "pin1.fall")  # a step
c.glue(1, lambda a, b: a | b, "pin0.rise", "pin0.fall")                              # A moved
c.glue(2, lambda a: a, "pin0.level")
c.glue(3, lambda b: b, "pin1.level")
c.glue(4, lambda moved, a, b: moved ^ a ^ b ^ 1, "glue1", "glue2", "glue3")          # direction
c.glue(5, lambda step: step, "glue0")                                                # shift
c.glue(6, lambda step: step, "glue5")                                                # save
c.shr(0, shift="glue5", din="glue4", push="glue6")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
