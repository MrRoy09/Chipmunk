"""Turn named connections into Chipmunk register writes.

    c = Config()
    c.cnt(0, period=29, start="go0", en="glue2")
    c.glue(0, lambda tick, sck: sck ^ tick, "cnt0", "glue0")
    c.pin(0, out="glue0", oe="1")
    c.writes()  -> [(address, byte), ...], in a safe order: pins switched on last
    set_registers(c.writes())  -> SPI messages for the host port

Signals: 0 1 cnt<0-7> (tick) shr<0-3> (dout) glue<0-15> fsm<0-1>.<0-3>
pin<0-7>.level/.rise/.fall txempty<0-3> rxfull<0-3> go<0-3> crc crczero
The register map and select numbers mirror src/fabric.sv.
"""

import itertools
import re

# name -> (first select, how many per half); order of ALL is the GLUE numbering
HALF = {"glue": (2, 8), "cnt": (10, 4), "go": (14, 2), "rise": (16, 4), "fall": (20, 4),
        "level": (24, 4), "fsm": (28, 4), "shr": (32, 2), "txempty": (34, 2), "rxfull": (36, 2),
        "crc": (38, 1), "crczero": (39, 1)}
ALL = [("cnt", 8), ("shr", 4), ("glue", 16), ("fsm", 8), ("level", 8), ("rise", 8), ("fall", 8),
       ("txempty", 4), ("rxfull", 4), ("go", 4), ("crc", 1), ("crczero", 1)]
SINGLE = {"crc", "crczero"}  # one of these on the chip, offered to both halves
PAIRS = [(0, 1), (2, 3), (0, 2), (1, 3), (0, 3), (1, 2)]

EDGES = {"rise", "fall"}
OFFERS = {
    "cnt.start": {"glue", "go", "partner"} | EDGES,
    "cnt.en": {"1", "glue", "fsm", "partner"} | EDGES,
    "shr.load": {"glue", "go", "cnt", "fall"},
    "shr.shift": {"glue", "cnt"} | EDGES,
    "shr.din": {"1", "glue", "level", "partner"},
    "shr.push": {"glue", "cnt"},
    "pin.out": {"1", "shr", "glue", "fsm", "crc"},
    "pin.oe": {"1", "glue", "fsm"},
    "fsm.in": {"glue", "cnt", "go", "level", "txempty", "rxfull", "crczero"} | EDGES,
    "crc.clear": {"glue", "go", "fsm"},
    "crc.en": {"glue", "cnt"} | EDGES,
    "crc.send": {"glue", "fsm"},
    "crc.din": {"glue", "shr", "level"},
}


def parse(name):
    """'pin3.fall' -> ('fall', 3), 'fsm1.2' -> ('fsm', 6)"""
    if m := re.fullmatch(r"pin(\d+)\.(level|rise|fall)", name):
        kind, n = m[2], int(m[1])
    elif m := re.fullmatch(r"fsm([01])\.([0-3])", name):
        kind, n = "fsm", 4 * int(m[1]) + int(m[2])
    elif m := re.fullmatch(r"(cnt|shr|glue|txempty|rxfull|go)(\d+)", name):
        kind, n = m[1], int(m[2])
    elif name in SINGLE:
        kind, n = name, 0
    else:
        raise ValueError(f"unknown signal {name!r}")
    if n >= dict(ALL)[kind]:
        raise ValueError(f"no such signal {name!r}")
    return kind, n


def glue_select(k, i):
    """Select number that puts signal i (GLUE numbering) on GLUE input k."""
    offered = [q for q in range(6) if k in PAIRS[q]]
    return 3 * (i // 6) + offered.index(i % 6)


class Config:
    def __init__(self):
        self.regs = {}

    def _put(self, addr, value, size=1):
        for i in range(size):
            self.regs[addr + i] = value >> (8 * i) & 0xFF

    def _local(self, port, unit, per_half, name):
        """Select number for a short-list input, or an error if it is not offered."""
        name = str(name)
        if name == "0":
            return 0
        if name == "1":
            if "1" in OFFERS[port]:
                return 1
            raise ValueError(f"{port} of unit {unit} does not offer constant 1")
        kind, n = parse(name)
        first, count = HALF[kind]
        own = {"cnt.start": "cnt", "cnt.en": "cnt", "shr.din": "shr"}.get(port)
        ok = kind in OFFERS[port]
        if kind == own:
            ok = n == unit ^ 1 and (port != "cnt.en" or unit % 2 == 1)
        if not ok:
            raise ValueError(f"{port} of unit {unit} does not offer {name}")
        if kind not in SINGLE and n // count != unit // per_half:
            raise ValueError(f"{port} of unit {unit}: {name} is in the other half, go through a GLUE")
        return first + n % count

    def cnt(self, c, period, start_value=0, start="0", en="0"):
        self._put(8 * c, period, 2)
        self._put(8 * c + 2, start_value, 2)
        self._put(8 * c + 4, self._local("cnt.start", c, 4, start))
        self._put(8 * c + 5, self._local("cnt.en", c, 4, en))

    def shr(self, s, lsb_first=0, start_bit=0, load="0", shift="0", din="0", push="0", link=None):
        """link=r feeds TX FIFO s from RX FIFO r instead of from the host."""
        a = 0x40 + 8 * s
        if link is not None:
            if link not in range(4):
                raise ValueError(f"no RX FIFO {link}")
            for other in range(4):
                b = self.regs.get(0x40 + 8 * other, 0)
                if other != s and b & 4 and b >> 4 == link:
                    raise ValueError(f"RX FIFO {link} already feeds TX FIFO {other}")
        self._put(a, lsb_first | start_bit << 1 | (0 if link is None else 4 | link << 4))
        for i, (port, name) in enumerate([("load", load), ("shift", shift), ("din", din), ("push", push)]):
            self._put(a + 1 + i, self._local(f"shr.{port}", s, 2, name))

    def pin(self, p, out="0", oe="0", open_drain=0):
        a = 0x60 + 4 * p
        self._put(a, open_drain)
        self._put(a + 1, self._local("pin.out", p, 4, out))
        self._put(a + 2, self._local("pin.oe", p, 4, oe))

    def glue(self, g, fn, *names):
        """fn takes one 0/1 argument per name; its truth table becomes the LUT."""
        index = {}
        for kind, count in ALL:
            for n in range(count):
                index[kind, n] = len(index)
        sigs = [index[parse(n)] for n in names]
        for places in itertools.permutations(range(4), len(sigs)):
            if all(k in PAIRS[i % 6] for k, i in zip(places, sigs)):
                break
        else:
            raise ValueError(f"glue{g}: {names} compete for the same inputs, use a second GLUE")
        lut = 0
        for v in range(16):
            lut |= (int(fn(*(v >> k & 1 for k in places))) & 1) << v
        a = 0x80 + 8 * g
        self._put(a, lut, 2)
        for k in range(4):
            self._put(a + 2 + k, 0)
        for k, i in zip(places, sigs):
            self._put(a + 2 + k, glue_select(k, i))

    def fsm(self, f, inputs, rows):
        """rows: state -> (wait for, next, outputs) or (wait for, check, yes, no, outputs).
        Signals are named as in inputs; outputs is a 4-bit number, bit k = fsm<f>.<k>."""
        base = 0x100 + 0x80 * f
        states = list(rows)
        if len(inputs) > 8 or len(states) > 16:
            raise ValueError("an FSM has 8 inputs and 16 rows")
        for k in range(8):
            self._put(base + 0x40 + k, self._local("fsm.in", f, 1, inputs[k]) if k < len(inputs) else 0)
        for r, state in enumerate(states):
            row = rows[state]
            wait, check, yes, no, out = row if len(row) == 5 else (row[0], row[0], row[1], row[1], row[2])
            word = (inputs.index(wait) << 15 | inputs.index(check) << 12
                    | states.index(yes) << 8 | states.index(no) << 4 | out)
            self._put(base + 4 * r, word, 3)

    def crc(self, poly, width, ones=0, invert=0, clear="0", en="0", send="0", din="0"):
        """poly as in the tables (CAN is 0x4599, width 15), not the reversed form.
        It listens to signals of half 0; use a GLUE for the others."""
        if not (1 <= width <= 16 and poly >> width == 0 and poly & 1):
            raise ValueError(f"not a CRC-{width} polynomial: {poly:#x}")
        self._put(0x148, poly << (16 - width), 2)
        self._put(0x14A, ones | invert << 1)
        for i, (port, name) in enumerate([("clear", clear), ("en", en), ("send", send), ("din", din)]):
            self._put(0x14B + i, self._local(f"crc.{port}", 0, 1, name))

    def writes(self):
        """In the order that keeps a half-written setup quiet. A GLUE gets its inputs first
        and its LUT later: with the LUT still 0 it stays low, but a finished LUT on unset
        inputs, which read 0, could start something. Then the counters, once everything
        they feed is ready. Pin enables go last, so no pin drives before its logic has settled."""
        def turn(a):
            if a < 0x40:
                return 2  # CNT
            if 0x60 <= a < 0x80 and a % 4 == 2:
                return 3  # pin enable
            return 0x80 <= a < 0x100 and a % 8 < 2  # GLUE LUT
        return sorted(self.regs.items(), key=lambda w: (turn(w[0]), w[0]))


# ---- host port messages (src/host_port.sv): one list of bytes per CS-low period ----

def set_registers(writes):
    """Runs of neighbouring addresses share one message."""
    messages, following = [], None
    for addr, byte in writes:
        if addr != following:
            messages.append([addr >> 8, addr & 0xFF])
        messages[-1].append(byte)
        following = addr + 1
    return messages


def push(lane, data):
    return [0x10 | lane, *data]


def read(lane, count):
    """The reply to byte 0 is {tx_full, RX byte waiting}; the data follows."""
    return [0x20 | lane] + [0] * count


def go(*lanes):
    return [0x30 | sum(1 << n for n in lanes)]


def clear_tx(*lanes):
    return [0x40 | sum(1 << n for n in lanes)]


def clear_rx(*lanes):
    return [0x50 | sum(1 << n for n in lanes)]


def status():
    """Reply bytes 1 and 2: {tx_full, tx_empty}, {rx_full, rx_empty}."""
    return [0x60, 0, 0]
