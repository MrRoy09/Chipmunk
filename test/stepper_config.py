"""Stepper motor driver (A4988, TMC2209 and the like), for stepper_tb.sv. STEP pin0, DIR pin1.

Write move(), then go0: it makes exactly that many steps. Wait for them to end before the next
move(). The speed is constant; for a ramp, make several short moves.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config, address  # noqa: E402



def move(steps, rate, forward=True, cnts=(0, 1), pin="pin1"):
    """Register writes for 1 to 65536 steps at this many per second. cnts and pin, if placed:
    the direction may then be on a PIN or an OUT."""
    half = round(60e6 / rate / 2)
    if not (1 <= steps <= 65536 and 60 <= half <= 65536):
        raise ValueError("1 to 65536 steps, 458 to 500000 a second")
    a, b = (address("cnt", n) for n in cnts)
    dir_out = address(pin[:3], int(pin[3:])) + (pin[:3] == "pin")  # a constant 0 or 1
    return [(a, half - 1 & 255), (a + 1, half - 1 >> 8), (b, steps - 1 & 255), (b + 1, steps - 1 >> 8),
            (dir_out, int(forward))]


c = Config()
c.cnt(0, period=2999, start="go0", en="glue2")                                    # half a step
c.cnt(1, period=199, start="go0", en="glue1")                                     # steps
c.glue(0, lambda tick, y: y ^ tick, "cnt0", "glue0")                              # STEP
c.glue(1, lambda tick, y: tick & y, "cnt0", "glue0")                              # a step ends
c.glue(2, lambda go, y, done: go | y & (1 ^ done), "go0", "glue2", "cnt1")        # moving
c.pin(0, out="glue0", oe=1)
c.pin(1, out=1, oe=1)

assert [a for a, _ in move(1, 1000)] == [0, 1, 8, 9, 0xB5] and move(1, 1000, pin="out3")[-1] == (0x1C0, 1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
