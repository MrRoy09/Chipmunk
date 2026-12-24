"""For link_tb.sv: go moves a byte from TX FIFO s through SHR s into RX FIFO s.
The testbench sets the links itself."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

c = Config()
for s in range(6):
    g = 12 * (s // 2) + s % 2
    c.glue(g, lambda go: go, f"go{s}")
    c.shr(s, load=f"go{s}", push=f"glue{g}")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
