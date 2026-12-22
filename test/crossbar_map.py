"""What every select value of every unit input should give, for crossbar_tb.sv.

One line per (input, select): input number, register address, select, expected
signal (its place in `names`), or fe for constant 1, ff for "reads 0".
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import COUNT, HALF, HEARD, REACH, Config, cnt_address, glue_index, glue_select  # noqa: E402

names = []
for kind in HEARD:
    for n in range(COUNT.get(kind, 18)):
        half, place = divmod(n, 6)
        if kind not in COUNT and n in (14, 15, 17):
            continue  # the third block has PIN 8, PIN 9 and IN 4 only
        names.append((f"pin{4 * half + place}.{kind}" if place < 4 else f"in{2 * half + place - 4}.{kind}")
                     if kind in ("level", "rise", "fall") else f"fsm{n // 4}.{n % 4}" if kind == "fsm" else f"{kind}{n}")
names += ["crc", "crczero"] + [f"fsm{f}.{k}" for f in (2, 3, 4) for k in range(4)]
names += [f"cross{x}" for x in range(12)] + [f"match{s}" for s in range(5)]

# (port, unit, units per half, register address), in the order crossbar_tb.sv gathers them
ports = [("cnt.start", c, 6, cnt_address(c) + 4) for c in range(16)]
ports += [("cnt.en", c, 6, cnt_address(c) + 5) for c in range(16)]
for i, port in enumerate(("load", "shift", "din", "push")):
    ports += [(f"shr.{port}", s, 2, (0x61 + 8 * s if s < 4 else 0xE1) + i) for s in range(5)]
ports += [("pin.out", p, 4, (0x81 if p < 8 else 0xC9) + 4 * p) for p in range(10)]
ports += [("pin.oe", p, 4, (0x82 if p < 8 else 0xCA) + 4 * p) for p in range(10)]
ports += [("pin.out", o, 3, 0xA0 + o) for o in range(7)]
ports += [("fsm.in", f, 1, 0x240 + 0x80 * f + k) for f in range(2) for k in range(8)]
ports += [("fsm.in", f, 1, (0x270 + 0x80 * f if f < 2 else 0x320) + k) for f in range(3) for k in range(8)]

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
    if port == "fsm.in":  # offered to three of the eight inputs
        want = {sel: n for sel, n in want.items() if (addr % 8 - sel) % 8 in (0, 1, 3)}
    rows.append((addr, want))
glue_rows = set()  # these have 5-bit selects
for g in range(32):
    hears = {}
    for name in names:
        try:
            hears[glue_index(g // 12, name)] = names.index(name)
        except ValueError:
            pass
    assert g >= 24 or sorted(hears) == list(range(62))
    for k in range(4):
        rows.append((0x102 + 8 * g + k, {glue_select(k, i): n for i, n in hears.items() if REACH[k] >> i & 1}))
        glue_rows.add(len(rows) - 1)
for i, port in enumerate(("clear", "en", "send", "din")):
    want = {}
    for name in names:
        try:
            want[cfg._local(f"crc.{port}", 0, 1, name)] = names.index(name)
        except ValueError:
            pass
    rows.append((0xB3 + i, want))

for x in range(12):
    rows.append(((0xA8 if x < 8 else 0xF0) + x, {cfg._local("cross", x, 4, f"glue{g}"): names.index(f"glue{g}")
                            for g in range(12 * (x // 4), min(32, 12 * (x // 4) + 12))}))

for n, (addr, want) in enumerate(rows):
    for sel in range(64):
        print(f"{n:03x} {addr:03x} {sel:02x} {want.get(sel % 32 if n in glue_rows else sel, 0xFF):02x}")
