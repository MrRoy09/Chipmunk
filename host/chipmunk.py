"""Turn named connections into Chipmunk register writes.

    c = Config()
    c.cnt(0, period=29, start="go0", en="glue2")
    c.glue(0, lambda tick, sck: sck ^ tick, "cnt0", "glue0")
    c.pin(0, out="glue0", oe="1")
    c.writes()  -> [(address, byte), ...], in a safe order: pins switched on last
    set_registers(c.writes())  -> SPI messages for the host port

Signals: 0 1 cnt<0-11> (tick) shr<0-3> (dout) glue<0-23> fsm<0-3>.<0-3>
pin<0-7>.level/.rise/.fall in<0-3>.level/.rise/.fall txempty<0-3> rxfull<0-3> go<0-3>
crc crczero

The chip has two identical halves. Half 0 has CNT 0-5, SHR 0-1, GLUE 0-11, FSM 0 and 2, PIN 0-3,
OUT 0-2, IN 0-1, go 0-1 and the inputs of the CRC; half 1 has the rest. A GLUE hears its
own half, the GLUEs of the other half, and the CRC; every other input only its own half.
The register map and select numbers mirror src/fabric.sv.
"""

import functools
import itertools
import re

# name -> (first select, how many per half)
HALF = {"glue": (2, 12), "cnt": (14, 6), "go": (20, 2), "rise": (22, 6), "fall": (28, 6),
        "level": (34, 6), "fsm": (40, 4), "shr": (44, 2), "txempty": (46, 2), "rxfull": (48, 2),
        "crc": (50, 1), "crczero": (51, 1), "small": (52, 4)}  # small: FSM 2 and 3, 8 rows
# The order in which a GLUE numbers its own half; then come the other half's GLUEs,
# the CRC and the small FSM of its own half.
HEARD = ["cnt", "shr", "glue", "fsm", "level", "rise", "fall", "txempty", "rxfull", "go"]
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
    if m := re.fullmatch(r"(pin|in)(\d+)\.(level|rise|fall)", name):
        kind, n = m[3], int(m[2])  # numbered per half: 4 PINs, then 2 INs
        if n >= {"pin": 8, "in": 4}[m[1]]:
            raise ValueError(f"no such signal {name!r}")
        n = 6 * (n // 4) + n % 4 if m[1] == "pin" else 6 * (n // 2) + 4 + n % 2
    elif m := re.fullmatch(r"fsm([0-3])\.([0-3])", name):
        kind, n = "fsm" if m[1] < "2" else "small", 4 * (int(m[1]) % 2) + int(m[2])
    elif m := re.fullmatch(r"(cnt|shr|glue|txempty|rxfull|go)(\d+)", name):
        kind, n = m[1], int(m[2])
    elif name in SINGLE:
        kind, n = name, 0
    else:
        raise ValueError(f"unknown signal {name!r}")
    if n >= (1 if kind in SINGLE else 2 * HALF[kind][1]):
        raise ValueError(f"no such signal {name!r}")
    return kind, n


def glue_index(half, name):
    """The number a GLUE in this half has for a signal, or an error if it cannot hear it."""
    kind, n = parse(name)
    first = 0
    for k in HEARD:
        count = HALF[k][1]
        if k == kind and n // count == half:
            return first + n % count
        first += count
    if kind == "glue":
        return first + n % 12
    if kind in SINGLE:
        return first + 12 + (kind == "crczero")
    if kind == "small" and n // 4 == half:
        return first + 14 + n % 4
    raise ValueError(f"{name} is in the other half, go through a GLUE there")


def glue_select(k, i):
    """Select number that puts signal i (GLUE numbering) on GLUE input k."""
    offered = [q for q in range(6) if k in PAIRS[q]]
    return 3 * (i // 6) + offered.index(i % 6)


def kept(method):
    """Remember the call, so that place.py can repeat it with other units."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        method(self, *args, **kwargs)
        self.calls.append((method.__name__, args, kwargs))
    return wrapper


class Config:
    def __init__(self):
        self.regs = {}
        self.calls = []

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
        ok = ("fsm" if kind == "small" else kind) in OFFERS[port]
        if kind == own:
            ok = n == unit ^ 1 and (port != "cnt.en" or unit % 2 == 1)
        if not ok:
            raise ValueError(f"{port} of unit {unit} does not offer {name}")
        if kind not in SINGLE and n // count != unit // per_half:
            raise ValueError(f"{port} of unit {unit}: {name} is in the other half, go through a GLUE")
        return first + n % count

    @kept
    def cnt(self, c, period, start_value=0, start="0", en="0"):
        self._put(8 * c, period, 2)
        self._put(8 * c + 2, start_value, 2)
        self._put(8 * c + 4, self._local("cnt.start", c, 6, start))
        self._put(8 * c + 5, self._local("cnt.en", c, 6, en))

    @kept
    def shr(self, s, lsb_first=0, start_bit=0, load="0", shift="0", din="0", push="0", link=None):
        """link=r feeds TX FIFO s from RX FIFO r instead of from the host."""
        a = 0x60 + 8 * s
        if link is not None:
            if link not in range(4):
                raise ValueError(f"no RX FIFO {link}")
            for other in range(4):
                b = self.regs.get(0x60 + 8 * other, 0)
                if other != s and b & 4 and b >> 4 == link:
                    raise ValueError(f"RX FIFO {link} already feeds TX FIFO {other}")
        self._put(a, lsb_first | start_bit << 1 | (0 if link is None else 4 | link << 4))
        for i, (port, name) in enumerate([("load", load), ("shift", shift), ("din", din), ("push", push)]):
            self._put(a + 1 + i, self._local(f"shr.{port}", s, 2, name))

    @kept
    def pin(self, p, out="0", oe="0", open_drain=0):
        a = 0x80 + 4 * p
        self._put(a, open_drain)
        self._put(a + 1, self._local("pin.out", p, 4, out))
        self._put(a + 2, self._local("pin.oe", p, 4, oe))

    @kept
    def out(self, o, out):
        """A pin that only drives. It is low until this is set, so give a wire that must
        idle high before that, such as an SPI chip select, a PIN instead."""
        self._put(0xA0 + o, self._local("pin.out", o, 3, out))

    @kept
    def glue(self, g, fn, *names):
        """fn takes one 0/1 argument per name; its truth table becomes the LUT."""
        sigs = [glue_index(g // 12, n) for n in names]
        for places in itertools.permutations(range(4), len(sigs)):
            if all(k in PAIRS[i % 6] for k, i in zip(places, sigs)):
                break
        else:
            raise ValueError(f"glue{g}: {names} compete for the same inputs, use a second GLUE")
        lut = 0
        for v in range(16):
            lut |= (int(fn(*(v >> k & 1 for k in places))) & 1) << v
        a = 0x100 + 8 * g
        self._put(a, lut, 2)
        for k in range(4):
            self._put(a + 2 + k, 0)
        for k, i in zip(places, sigs):
            self._put(a + 2 + k, glue_select(k, i))

    @kept
    def fsm(self, f, inputs, rows):
        """rows: state -> (wait for, next, outputs) or (wait for, check, yes, no, outputs).
        Signals are named as in inputs; outputs is a 4-bit number, bit k = fsm<f>.<k>.
        FSM 0 and 1 have 16 rows, FSM 2 and 3 have 8."""
        base, most, sel = (0x200 + 0x80 * f, 16, 0x40) if f < 2 else (0x250 + 0x80 * (f - 2), 8, 0x20)
        states = list(rows)
        if len(inputs) > 8 or len(states) > most:
            raise ValueError(f"FSM {f} has 8 inputs and {most} rows")
        for k in range(8):
            self._put(base + sel + k, self._local("fsm.in", f % 2, 1, inputs[k]) if k < len(inputs) else 0)
        for r, state in enumerate(states):
            row = rows[state]
            wait, check, yes, no, out = row if len(row) == 5 else (row[0], row[0], row[1], row[1], row[2])
            word = (inputs.index(wait) << 15 | inputs.index(check) << 12
                    | states.index(yes) << 8 | states.index(no) << 4 | out)
            self._put(base + 4 * r, word, 3)

    @kept
    def crc(self, poly, width, ones=0, invert=0, clear="0", en="0", send="0", din="0"):
        """poly as in the tables (CAN is 0x4599, width 15), not the reversed form.
        It listens to signals of half 0; use a GLUE for the others."""
        if not (1 <= width <= 16 and poly >> width == 0 and poly & 1):
            raise ValueError(f"not a CRC-{width} polynomial: {poly:#x}")
        self._put(0xB0, poly << (16 - width), 2)
        self._put(0xB2, ones | invert << 1)
        for i, (port, name) in enumerate([("clear", clear), ("en", en), ("send", send), ("din", din)]):
            self._put(0xB3 + i, self._local(f"crc.{port}", 0, 1, name))

    def writes(self):
        """In the order that keeps a half-written setup quiet. A GLUE gets its inputs first
        and its LUT later: with the LUT still 0 it stays low, but a finished LUT on unset
        inputs, which read 0, could start something. Then the counters, once everything
        they feed is ready, in the order cnt() was called: give a counter that keeps another one
        from running out first. Pin enables go last, so no pin drives before its logic has settled."""
        given = {a: i for i, a in enumerate(self.regs)}

        def turn(a):
            if a < 0x60:
                return 2  # CNT
            if 0x80 <= a < 0xA0 and a % 4 == 2 or 0xA0 <= a < 0xB0:
                return 3  # PIN enable, OUT
            return 0x100 <= a < 0x200 and a % 8 < 2  # GLUE LUT
        return sorted(self.regs.items(), key=lambda w: (turn(w[0]), given[w[0]] if w[0] < 0x60 else w[0]))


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
