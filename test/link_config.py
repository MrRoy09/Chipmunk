"""For link_tb.sv: go moves a byte from TX FIFO s through SHR s into RX FIFO s.
The testbench sets the links itself."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

c = Config()
for s, g in enumerate((0, 1, 12, 13)):
    c.glue(g, lambda go: go, f"go{s}")
    c.shr(s, load=f"go{s}", push=f"glue{g}")

# The library must refuse links that would lose bytes or do not exist.
bad = Config()
bad.shr(1, link=0)
bad.shr(1, link=0)  # setting the same one again is fine
for s, r in ((2, 0), (2, 4)):
    try:
        bad.shr(s, link=r)
    except ValueError:
        continue
    raise SystemExit(f"link={r} on SHR {s} was accepted")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
