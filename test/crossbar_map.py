"""What every select value of every unit input should give, for crossbar_tb.sv.

One line per (input, select): input number, register address, select, expected
signal (GLUE numbering), or fe for constant 1, ff for "reads 0".
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import ALL, PAIRS, Config, glue_select  # noqa: E402

names = []
for kind, count in ALL:
    for n in range(count):
        names.append(f"pin{n}.{kind}" if kind in ("level", "rise", "fall")
                     else f"fsm{n // 4}.{n % 4}" if kind == "fsm" else kind if count == 1 else f"{kind}{n}")

# (port, unit, units per half, register address), in the order crossbar_tb.sv gathers them
ports = [("cnt.start", c, 4, 8 * c + 4) for c in range(8)]
ports += [("cnt.en", c, 4, 8 * c + 5) for c in range(8)]
for i, port in enumerate(("load", "shift", "din", "push")):
    ports += [(f"shr.{port}", s, 2, 0x41 + 8 * s + i) for s in range(4)]
ports += [("pin.out", p, 4, 0x61 + 4 * p) for p in range(8)]
ports += [("pin.oe", p, 4, 0x62 + 4 * p) for p in range(8)]
ports += [("fsm.in", f, 1, 0x140 + 0x80 * f + k) for f in range(2) for k in range(8)]

cfg = Config()
rows = []
for port, unit, per_half, addr in ports:
    want = {}
    for name in ["1"] + names:
        try:
            sel = cfg._local(port, unit, per_half, name)
        except ValueError:
            continue
        assert sel not in want
        want[sel] = 0xFE if name == "1" else names.index(name)
    rows.append((addr, want))
for g in range(16):
    for k in range(4):
        rows.append((0x82 + 8 * g + k, {glue_select(k, i): i for i in range(len(names)) if k in PAIRS[i % 6]}))
for i, port in enumerate(("clear", "en", "send", "din")):
    want = {}
    for name in names:
        try:
            want[cfg._local(f"crc.{port}", 0, 1, name)] = names.index(name)
        except ValueError:
            pass
    rows.append((0x14B + i, want))

for n, (addr, want) in enumerate(rows):
    for sel in range(64):
        print(f"{n:02x} {addr:03x} {sel:02x} {want.get(sel, 0xFF):02x}")
