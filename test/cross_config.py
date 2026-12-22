"""For cross_tb.sv: all eight CROSS wires at once, each from an input of one half to a pin of the other."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

c = Config()
for x, wire in enumerate(("in0.level", "in1.level", "pin0.level", "pin1.level",
                          "in2.level", "in3.level", "pin4.level", "pin5.level")):
    here, there = 12 * (x // 4), 12 - 12 * (x // 4)
    c.glue(here + x % 4, lambda a: a, wire)
    c.cross(x, f"glue{here + x % 4}")
    c.glue(there + 6 + x % 4, lambda a: a, f"cross{x}")
for x in range(3):
    c.out(3 + x, f"glue{18 + x}")
    c.out(x, f"glue{6 + x}")
c.pin(6, out="glue21", oe=1)
c.pin(2, out="glue9", oe=1)

for bad in ("glue12", "cross0"):  # half 0 hears neither the other GLUEs nor its own wires
    try:
        c.glue(11, lambda a: a, bad)
    except ValueError:
        continue
    raise SystemExit(f"half 0 accepted {bad}")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
