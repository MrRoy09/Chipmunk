"""What every select value of every unit input of a block should give, for block_tb.sv.

Written from the tables at the top of src/block.sv, not from its code. One line per
(input, select): input number, register address, select, expected signal, or ff for "reads 0".
"""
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

for n, (addr, want) in enumerate(rows):
    for sel in range(64):
        print(f"{n:02x} {addr:02x} {sel:02x} {want.get(sel, 0xFF):02x}")
