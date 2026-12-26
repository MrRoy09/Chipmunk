"""MCS-48, the bus of Intel's 8048: the chip is the processor and fetches from an outside ROM. 14 wires: ALE, PSEN, 8 that
carry the low half of the address and then the data, and 4 for the rest of the address. A fetch takes 2.5 us,
as with a 6 MHz crystal. It fetches what the host tells it to; it does not run the program.

Lanes 0 to 5 hold 12 levels (two each), as in gpib.py. While PSEN is low, lanes 0, 2 and 4 take the data in, three wires
each (two for lane 4), one after the other. The host queues lane 0 last and gets three bytes back for a fetch.
"""
from fit import Draft, fit

c = Draft()
ALE, OE, NO_PSEN, TAKE = 1, 2, 4, 8
c.cnt(0, period=14, en=1)  # 250 ns
c.glue(10, lambda e: 1 ^ e, "txempty0")
c.fsm(0, ["cnt0", "glue10"], {
    "idle": ("glue10", "a1", NO_PSEN),
    "a1": ("cnt0", "a2", ALE | OE | NO_PSEN), "a2": ("cnt0", "a3", ALE | OE | NO_PSEN), "a3": ("cnt0", "a4", OE | NO_PSEN), "a4": ("cnt0", "p1", NO_PSEN),
    "p1": ("cnt0", "p2", 0), "p2": ("cnt0", "p3", 0), "p3": ("cnt0", "p4", TAKE), "p4": ("cnt0", "e1", TAKE),
    "e1": ("cnt0", "e2", NO_PSEN), "e2": ("cnt0", "idle", NO_PSEN)})
c.glue(11, lambda ale: ale, "fsm0.0")
c.glue(0, lambda ale, was: ale & (1 ^ was), "fsm0.0", "glue11")  # load as ALE rises
c.glue(1, lambda v: v, "fsm0.1")
c.glue(2, lambda v: v, "fsm0.3")
SECOND, THIRD, SHIFT, PUSH = 1, 2, 4, 8
for b in range(3):
    def g(n):
        return f"glue{12 * b + n}"

    c.cross(b, f"glue{b}")
    lane, pin, f, wires = 2 * b, 3 * b, 2 * b or 1, 3 - (b == 2)
    if b:
        for n in range(3):  # load, drive, take
            c.glue(12 * b + n, lambda v: v, f"cross{n}")
    rows = {"rest": (g(2), "0a", 0)}
    for n in range(wires):
        after = "push" if n == wires - 1 else f"{n + 1}a"
        rows.update({f"{n}{k}": (g(2), next_, (0, SECOND, THIRD)[n] | (SHIFT if k == "d" else 0))
                     for k, next_ in zip("abcd", (f"{n}b", f"{n}c", f"{n}d", after))})
    rows |= {"push": (g(2), "over", PUSH), "over": ("1", g(2), "over", "rest", 0)}
    c.fsm(f, [g(2), "1"], rows)

    def pick(a, b, second):
        return b if second else a
    c.glue(12 * b + 3, pick, f"pin{pin}.level", f"pin{pin + 1}.level", f"fsm{f}.0")
    if wires == 3:
        c.glue(12 * b + 4, pick, g(3), f"pin{pin + 2}.level", f"fsm{f}.1")
    c.glue(12 * b + 5, lambda v: v, f"fsm{f}.2")
    c.glue(12 * b + 6, lambda v: v, f"fsm{f}.3")
    c.shr(lane, load=g(0), shift=g(5), din=g(wires + 1), push=g(6), match=0x40, mask=0x40)
    c.shr(lane + 1, load=g(0), match=0x40, mask=0x40)
    c.glue(12 * b + 7, lambda v: v, f"match{lane}")
    c.glue(12 * b + 8, lambda v: v, f"match{lane + 1}")
    c.pin(pin, out=f"shr{lane}", oe=g(1))
    c.pin(pin + 1, out=g(7), oe=g(1))
    if wires == 3:
        c.pin(pin + 2, out=f"shr{lane + 1}", oe=g(1))
c.out(0, "fsm0.0")   # ALE
c.out(1, "fsm0.2")   # PSEN
c.out(2, "glue8")    # A8
c.out(3, "glue20")   # A9
c.out(5, "shr5")     # A10
c.out(6, "glue32")   # A11
c = fit(c)


def lanes(address):
    """The bytes for lanes 0 to 5."""
    a = [address >> k & 1 for k in range(12)]
    return [a[m] << 7 | a[n] << 6 for m, n in ((0, 1), (2, 8), (3, 4), (5, 9), (6, 7), (10, 11))]


# add 2 and 3, store it, call a routine in the other half of the ROM
ROM = {0x000: 0x04, 0x001: 0x34, 0x034: 0x23, 0x035: 0x02, 0x036: 0x03, 0x037: 0x03, 0x038: 0xA0, 0x039: 0xF5, 0x03A: 0xB4, 0x03B: 0xC7, 0xDC7: 0x5A, 0xDC8: 0xFF, 0xA55: 0x00}
FILES = {"rom": [v for a, d in ROM.items() for v in (a, d, *reversed(lanes(a)))] + [0xFFFF]}
RATE, WIRES = 24_000_000, 16
DECODE = "mcs48:ale=8:psen=9:" + ":".join(f"d{n}={n}" for n in range(8)) + ":a8=10:a9=11:a10=13:a11=14"
WANT = [f"{a:04X}:{d:02X}" for a, d in ROM.items()]
