"""What every select value of every unit input of a block should give, for block_tb.sv.

Written from the tables at the top of src/block.sv, not from its code, and checked against
host/chipmunk.py too. One line per
(input, select): input number, register address, select, expected signal, or ff for "reads 0".
"""
import pathlib
import sys

KINDS = [("0", 1), ("1", 1), ("glue", 12), ("cnt", 6), ("go", 2), ("rise", 6), ("fall", 6), ("level", 6),
         ("fsm", 8), ("shr", 2), ("txempty", 2), ("rxfull", 2), ("crc", 1), ("crczero", 1), ("match", 2),
         ("cross", 6)]
SIGNALS = [(kind, n) for kind, count in KINDS for n in range(count)]
assert len(SIGNALS) == 64


def listed(*kinds, also=()):
    """Select -> signal for an input with a 6-bit select. Select 0 is signal 0, constant 0."""
    return {i: i for i, s in enumerate(SIGNALS) if s[0] in kinds or s in also}


rows = []
for c in range(6):
    rows.append((8 * c + 4, listed("glue", "go", "rise", "fall", also=[("cnt", c ^ 1)])))
for c in range(6):
    rows.append((8 * c + 5, listed("1", "glue", "rise", "fall", "fsm", also=[("cnt", c - 1)] if c % 2 else [])))
for i, kinds in enumerate((("glue", "go", "cnt", "fall"), ("glue", "cnt", "rise", "fall"),
                           ("1", "glue", "level"), ("glue", "cnt"))):
    for s in range(2):
        rows.append((0x31 + 8 * s + i, listed(*kinds, also=[("shr", 1 - s)] if i == 2 else [])))
for g in range(12):
    for k in range(4):
        offered = [i for i in range(64) if k in (i % 4, (i + 1 + i // 4 % 3) % 4)]
        assert len(offered) == 32
        rows.append((0x42 + 8 * g + k, {sel: offered[sel % 32] for sel in range(64)}))
for f in range(2):
    for k in range(8):
        kinds = listed("1", "glue", "cnt", "go", "level", "rise", "fall", "txempty", "rxfull", "crczero", "match")
        rows.append((0xA0 + 8 * f + k, {i: i for i in kinds if k in (i % 8, (i + 1) % 8, (i + 3) % 8)}))
for i, kinds in ((1, ("1", "shr", "glue", "fsm", "crc")), (2, ("1", "glue", "fsm"))):
    for p in range(3):
        rows.append((0xB0 + 4 * p + i, listed(*kinds)))
for o in range(3):
    rows.append((0xC0 + o, listed("1", "shr", "glue", "fsm", "crc")))
for x in range(3):
    rows.append((0xC8 + x, listed("glue")))
for kinds in (("glue", "go", "fsm"), ("glue", "cnt", "rise", "fall"), ("glue", "fsm"), ("glue", "shr", "level")):
    rows.append((0xFF, listed(*kinds)))  # the CRC's clear, en, send, din: ports, not registers


def library():
    """host/chipmunk.py must offer exactly the same, in all three blocks."""
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
    import chipmunk as cm

    def name(block, i):
        """What the library calls signal i of a block; None for a unit the block lacks."""
        kind, n = SIGNALS[i]
        if kind in ("0", "1", "crc", "crczero"):
            return kind
        if kind == "cross":
            return f"cross{[x for x in range(9) if x // 3 != block][n]}"
        unit, n, end = {"rise": ("pin" if n < 4 else "in", n % 4, f".{kind}"), "fsm": ("fsm", n // 4, f".{n % 4}")
                        }.get("rise" if kind in ("rise", "fall", "level") else kind,
                              ("shr" if kind in cm.LANE else kind, n, ""))
        if n >= cm.UNITS[unit][block]:
            return None
        return f"{kind if kind in cm.LANE else unit}{cm.first(unit, block) + n}{end}"

    ports = [("cnt.start", c) for c in range(6)] + [("cnt.en", c) for c in range(6)]
    ports += [(f"shr.{p}", s) for p in ("load", "shift", "din", "push") for s in range(2)]
    ports += [("glue", g) for g in range(12) for _ in range(4)] + [("fsm.in", f) for f in range(2) for _ in range(8)]
    ports += [(p, n) for p in ("pin.out", "pin.oe") for n in range(3)] + [("out", o) for o in range(3)]
    ports += [("cross", x) for x in range(3)] + [(f"crc.{p}", 0) for p in ("clear", "en", "send", "din")]
    assert len(ports) == len(rows)
    chip = cm.Config()
    for block in range(3):
        for (port, i), (addr, want) in zip(ports, rows):
            kind = port.split(".")[0]
            if kind == "crc" and block or kind != "crc" and i >= cm.UNITS[kind][block]:
                continue
            unit = 0 if kind == "crc" else cm.first(kind, block) + i
            if kind != "crc":
                assert 0 <= addr + 0x100 * block - cm.address(kind, unit) < cm.SIZE[kind], (port, unit)
            got = {}
            for s in range(64):
                n = name(block, s)
                if n is None:
                    continue
                if kind == "glue":
                    if addr % 8 - 2 in cm.glue_reach(s):
                        got[cm.glue_select(addr % 8 - 2, s)] = s
                    continue
                try:
                    sel = chip._local("pin.out" if kind == "out" else port, unit, block, n)
                except ValueError:
                    continue
                if n != "0" and (kind != "fsm" or addr % 8 in cm.fsm_reach(s)):
                    got[sel] = s
            exist = {sel: s for sel, s in want.items() if name(block, s) and (kind != "glue" or sel < 32)}
            assert got == exist, (port, unit, got, exist)

    # What cannot be set up must be refused, not written.
    one = lambda a: a  # noqa: E731
    for wrong in (lambda c: (c.cnt(0, period=5), c.cnt(0, period=9)), lambda c: (c.crc(7, 8), c.crc(7, 8)),
                  lambda c: c.cnt(18, period=5), lambda c: c.pin(8), lambda c: c.out(7, "0"), lambda c: c.fsm(5, [], {}),
                  lambda c: c.cnt(0, period=65536), lambda c: c.cnt(0, period=5, start_value=-1),
                  lambda c: c.shr(0, match=256), lambda c: c.glue(0, one, "in5.level"), lambda c: c.glue(0, one, "go6"),
                  lambda c: c.glue(0, one, "glue12"), lambda c: c.glue(0, one, "cross0"), lambda c: c.cross(3, "glue0"),
                  lambda c: c.crc(7, 8, en="glue12"), lambda c: (c.shr(1, link=4), c.shr(5, link=4)),
                  lambda c: c.shr(0, link=6), lambda c: cm.go(6), lambda c: cm.push(6, [0]), lambda c: cm.read(-1, 1)):
        try:
            wrong(cm.Config())
        except ValueError:
            continue
        raise AssertionError(f"accepted: line {wrong.__code__.co_firstlineno}")


if __name__ == "__main__":
    library()
    for n, (addr, want) in enumerate(rows):
        for sel in range(64):
            print(f"{n:02x} {addr:02x} {sel:02x} {want.get(sel, 0xFF):02x}")
