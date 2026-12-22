"""What every select value of every unit input should give, for crossbar_tb.sv.

One line per (input, select): input number, register address, select, expected
signal (its place in `names`), or fe for constant 1, ff for "reads 0".
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import HALF, HEARD, PAIRS, Config, glue_index, glue_select  # noqa: E402

names = []
for kind in HEARD:
    for n in range(2 * HALF[kind][1]):
        half, place = divmod(n, 6)
        names.append((f"pin{4 * half + place}.{kind}" if place < 4 else f"in{2 * half + place - 4}.{kind}")
                     if kind in ("level", "rise", "fall") else f"fsm{n // 4}.{n % 4}" if kind == "fsm" else f"{kind}{n}")
names += ["crc", "crczero"] + [f"fsm{f}.{k}" for f in (2, 3) for k in range(4)]

# (port, unit, units per half, register address), in the order crossbar_tb.sv gathers them
ports = [("cnt.start", c, 6, 8 * c + 4) for c in range(12)]
ports += [("cnt.en", c, 6, 8 * c + 5) for c in range(12)]
for i, port in enumerate(("load", "shift", "din", "push")):
    ports += [(f"shr.{port}", s, 2, 0x61 + 8 * s + i) for s in range(4)]
ports += [("pin.out", p, 4, 0x81 + 4 * p) for p in range(8)]
ports += [("pin.oe", p, 4, 0x82 + 4 * p) for p in range(8)]
ports += [("pin.out", o, 3, 0xA0 + o) for o in range(6)]
ports += [("fsm.in", f, 1, 0x240 + 0x80 * f + k) for f in range(2) for k in range(8)]
ports += [("fsm.in", f, 1, 0x270 + 0x80 * f + k) for f in range(2) for k in range(8)]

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
for g in range(24):
    hears = {}
    for name in names:
        try:
            hears[glue_index(g // 12, name)] = names.index(name)
        except ValueError:
            pass
    assert sorted(hears) == list(range(66))
    for k in range(4):
        rows.append((0x102 + 8 * g + k, {glue_select(k, i): n for i, n in hears.items() if k in PAIRS[i % 6]}))
for i, port in enumerate(("clear", "en", "send", "din")):
    want = {}
    for name in names:
        try:
            want[cfg._local(f"crc.{port}", 0, 1, name)] = names.index(name)
        except ValueError:
            pass
    rows.append((0xB3 + i, want))

for n, (addr, want) in enumerate(rows):
    for sel in range(64):
        print(f"{n:02x} {addr:03x} {sel:02x} {want.get(sel, 0xFF):02x}")
