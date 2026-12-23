"""Turn named connections into Chipmunk register writes.

    c = Config()
    c.cnt(0, period=29, start="go0", en="glue2")
    c.glue(0, lambda tick, sck: sck ^ tick, "cnt0", "glue0")
    c.pin(0, out="glue0", oe="1")
    c.writes()  -> [(address, byte), ...], in a safe order: FSM tables first, pins switched on last
    set_registers(c.writes())  -> SPI messages for the host port

Signals: 0 1 cnt<0-15> (tick) shr<0-4> (dout) glue<0-31> fsm<0-4>.<0-3>
pin<0-9>.level/.rise/.fall in<0-4>.level/.rise/.fall txempty<0-4> rxfull<0-4> go<0-4>
cross<0-11> crc crczero match<0-4> (SHR's bits equal its match value; FSMs and GLUEs only)

The chip has two identical halves and a smaller third block. Half 0 has CNT 0-5, SHR 0-1, GLUE 0-11, FSM 0 and 2, PIN 0-3,
OUT 0-2, IN 0-1, go 0-1 and the inputs of the CRC; half 1 has as many again. Block 2 has
CNT 12-15, SHR 4, GLUE 24-31, FSM 4, PIN 8-9, OUT 6, IN 4 and go 4. It borrows its pads:
using PIN 8 takes the pad of PIN 3, PIN 9 that of PIN 7, OUT 6 that of OUT 2, and IN 4
hears the pad of IN 3. A GLUE hears its own block, some CROSS wires, and in the halves the
CRC; every other input only its own block. CROSS 0-3 go from half 0 to half 1 and 4-7 the
other way; block 2 hears 0, 1, 4 and 5, and sends 8-9 to half 0 and 10-11 to half 1.
The register map and select numbers mirror src/fabric.sv.
"""

import functools
import itertools
import re

# name -> (first select, how many per half)
HALF = {"glue": (2, 12), "cnt": (14, 6), "go": (20, 2), "rise": (22, 6), "fall": (28, 6),
        "level": (34, 6), "fsm": (40, 4), "shr": (44, 2), "txempty": (46, 2), "rxfull": (48, 2),
        "crc": (50, 1), "crczero": (51, 1), "small": (52, 4), "match": (56, 2),
        "cross": (None, 4)}  # small: FSM 2 and 3, 8 rows
# How many there are: the third block is numbered like a half but lacks some of each kind.
COUNT = {"glue": 32, "cnt": 16, "go": 5, "fsm": 8, "shr": 5, "txempty": 5, "rxfull": 5, "match": 5,
         "small": 12, "cross": 12, "crc": 1, "crczero": 1}
CROSS = [(4, 5, 6, 7, 8, 9), (0, 1, 2, 3, 10, 11), (0, 1, 4, 5)]  # which ones each block hears
PADS = {"pin8": "pin3", "pin9": "pin7", "out6": "out2", "in4": "in3"}  # what block 2 borrows
# The order in which a GLUE numbers its own block; then come four CROSS wires to it,
# the CRC, the small FSM of its own block, two more CROSS wires and the two matches.
HEARD = ["cnt", "shr", "glue", "fsm", "level", "rise", "fall", "txempty", "rxfull", "go"]
SINGLE = {"crc", "crczero"}  # one of these on the chip, offered to both halves
# Bit i of REACH[k]: GLUE input k is offered signal i.
REACH = [0x20aac58885029332,
         0x1635011034210625,
         0x28423245405c740a,
         0x13580c626ba008c8]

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
    "fsm.in": {"1", "glue", "cnt", "go", "level", "txempty", "rxfull", "crczero", "match"} | EDGES,
    "cross": {"glue"},
    "crc.clear": {"glue", "go", "fsm"},
    "crc.en": {"glue", "cnt"} | EDGES,
    "crc.send": {"glue", "fsm"},
    "crc.din": {"glue", "shr", "level"},
}


def parse(name):
    """'pin3.fall' -> ('fall', 3), 'fsm1.2' -> ('fsm', 6)"""
    if m := re.fullmatch(r"(pin|in)(\d+)\.(level|rise|fall)", name):
        kind, n = m[3], int(m[2])  # numbered per half: 4 PINs, then 2 INs
        if n >= {"pin": 10, "in": 5}[m[1]]:
            raise ValueError(f"no such signal {name!r}")
        n = 6 * (n // 4) + n % 4 if m[1] == "pin" else 6 * (n // 2) + 4 + n % 2
    elif m := re.fullmatch(r"fsm([0-4])\.([0-3])", name):
        f = int(m[1])
        kind, n = ("fsm", 4 * f + int(m[2])) if f < 2 else ("small", 4 * (f - 2) + int(m[2]))
    elif m := re.fullmatch(r"(cnt|shr|glue|txempty|rxfull|go|cross|match)(\d+)", name):
        kind, n = m[1], int(m[2])
    elif name in SINGLE:
        kind, n = name, 0
    else:
        raise ValueError(f"unknown signal {name!r}")
    if n >= COUNT.get(kind, 18):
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
    if kind == "cross" and n in CROSS[half]:
        i = CROSS[half].index(n)
        return first + (i if i < 4 else i + 6)
    if kind in SINGLE and half < 2:
        return first + 4 + (kind == "crczero")
    if kind == "small" and n // 4 == half:
        return first + 6 + n % 4
    if kind == "match" and n // 2 == half:
        return first + 12 + n % 2
    raise ValueError(f"{name} is not heard in block {half}, use a CROSS wire")


def glue_select(k, i):
    """Select number that puts signal i (GLUE numbering) on GLUE input k."""
    return bin(REACH[k] & (1 << i) - 1).count("1")


def glue_places(half, names):
    """Which GLUE input each signal goes to, or None if they compete for the same ones."""
    sigs = [glue_index(half, n) for n in names]
    for places in itertools.permutations(range(4), len(sigs)):
        if all(REACH[k] >> i & 1 for k, i in zip(places, sigs)):
            return places


def fsm_places(half, names):
    """Which FSM input each signal goes to, or None if they compete for the same ones.
    Signal i (its select number) reaches inputs i, i+1 and i+3, modulo 8."""
    def reach(name):
        if name == "1":
            return [1, 2, 4]
        kind, n = parse(name)
        i = HALF[kind][0] + n % HALF[kind][1]
        return [(i + d) % 8 for d in (0, 1, 3)]
    taken = {}  # input -> name

    def seat(name, tried):
        for k in reach(name):
            if k not in tried:
                tried.add(k)
                if k not in taken or seat(taken[k], tried):
                    taken[k] = name
                    return True
        return False
    if all(seat(n, set()) for n in names):
        return [next(k for k in taken if taken[k] == n) for n in names]


def fsm_inputs(inputs, rows):
    """The signals an FSM's inputs must carry for this table: those named, and a constant 1
    if the layout needs a jump row. Config.fsm and host/place.py both ask here, so the placer
    numbers the units for the inputs that will really be used."""
    return list(inputs) + ["1"] * (fsm_table(rows)[1] and "1" not in inputs)


ROWS = 0x400  # FSM f's row r: its high byte at ROWS + 0x80 f + 2 r, its low byte after it
RUN = 0x328   # bit f: FSM f runs


def fsm_table(rows):
    """Lay a table out for an FSM's memory block: ([(wait, check, target, out)], needs a 1).

    In the block a row goes to its target on yes and to the row below it on no. So the
    state a row goes to on no is put right below it. A state can only sit below one row, and
    the first state stays on row 0. Where the state cannot sit there, the row below is
      - a copy of it, if it does not branch: that behaves exactly like the state;
      - otherwise a jump: a row that waits for constant 1 and goes there. It drives the
        outputs of the state it goes to, so those are on time, but that state looks at its
        inputs one clock late. A row that stays on no (wait again) gets a jump back to itself.
    A row that does not branch names its wait signal twice, so it always takes its target."""
    states = list(rows)
    full = {s: (r if len(r) == 5 else (r[0], r[0], r[1], r[1], r[2])) for s, r in rows.items()}
    branch = {s: full[s][3] for s in states if full[s][2] != full[s][3]}
    below, seated = {}, {states[0]}
    for s, no in branch.items():
        end = no
        while end in below:
            end = below[end]
        if no not in seated and end != s:  # not below another row already, and not a loop
            below[s] = no
            seated.add(no)
    order = []  # (state, "row" / "copy" / "jump")
    for head in states:
        if head != states[0] and head in seated:
            continue
        s = head
        while True:
            order.append((s, "row"))
            if s not in branch:
                break
            if s not in below:
                order.append((branch[s], "jump" if branch[s] in branch else "copy"))
                break
            s = below[s]
    at = {s: i for i, (s, how) in enumerate(order) if how == "row"}
    table = []
    for s, how in order:
        wait, check, yes, _, out = full[s]
        if how == "jump":
            table.append(("1", "1", at[s], out))
        elif how == "copy" or s not in branch:
            table.append((wait, wait, at[yes], out))
        else:
            table.append((wait, check, at[yes], out))
    return table, any(how == "jump" for _, how in order)


def cnt_address(c):
    return 8 * c if c < 12 else 0xC0 + 8 * (c - 12)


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
        if n // count != unit // per_half and not (kind in SINGLE and unit // per_half < 2):
            raise ValueError(f"{port} of unit {unit}: {name} is in another block, use a CROSS wire and a GLUE")
        return first + n % count

    @kept
    def cnt(self, c, period, start_value=0, start="0", en="0"):
        a = cnt_address(c)
        self._put(a, period, 2)
        self._put(a + 2, start_value, 2)
        self._put(a + 4, self._local("cnt.start", c, 6, start))
        self._put(a + 5, self._local("cnt.en", c, 6, en))

    @kept
    def shr(self, s, lsb_first=0, start_bit=0, load="0", shift="0", din="0", push="0", link=None,
            match=None, mask=0xFF):
        """link=r feeds TX FIFO s from RX FIFO r instead of from the host.
        match=v makes the signal match<s> 1 while the SHR's bits that mask picks equal v's.
        The bits are numbered as in the byte the host reads or queues."""
        a = 0x60 + 8 * s if s < 4 else 0xE0
        if link is not None:
            if link not in range(4) or s == 4:
                raise ValueError(f"lane {s} cannot take bytes from RX FIFO {link}")
            for other in range(4):
                b = self.regs.get(0x60 + 8 * other, 0)
                if other != s and b & 4 and b >> 4 == link:
                    raise ValueError(f"RX FIFO {link} already feeds TX FIFO {other}")
        self._put(a, lsb_first | start_bit << 1 | (0 if link is None else 4 | link << 4))
        for i, (port, name) in enumerate([("load", load), ("shift", shift), ("din", din), ("push", push)]):
            self._put(a + 1 + i, self._local(f"shr.{port}", s, 2, name))
        if match is not None:
            if not (0 <= match < 256 and 0 <= mask < 256):
                raise ValueError(f"shr{s}: match and mask are bytes")
            self._put(a + 5, match)
            self._put(a + 6, mask)

    @kept
    def pin(self, p, out="0", oe="0", open_drain=0):
        a = 0x80 + 4 * p if p < 8 else 0xE8 + 4 * (p - 8)
        self._put(a, open_drain | (p >= 8) << 1)
        self._put(a + 1, self._local("pin.out", p, 4, out))
        self._put(a + 2, self._local("pin.oe", p, 4, oe))

    @kept
    def out(self, o, out):
        """A pin that only drives. It is low until this is set, so give a wire that must
        idle high before that, such as an SPI chip select, a PIN instead."""
        self._put(0xA0 + o, self._local("pin.out", o, 3, out) | (o == 6) << 7)

    @kept
    def cross(self, x, glue):
        """Take a GLUE to the GLUEs of another block, one clock later."""
        self._put((0xA8 if x < 8 else 0xF0) + x, self._local("cross", x, 4, glue))

    @kept
    def glue(self, g, fn, *names):
        """fn takes one 0/1 argument per name; its truth table becomes the LUT."""
        places = glue_places(g // 12, names)
        if places is None:
            raise ValueError(f"glue{g}: {names} compete for the same inputs, use a second GLUE")
        lut = 0
        for v in range(16):
            lut |= (int(fn(*(v >> k & 1 for k in places))) & 1) << v
        a = 0x100 + 8 * g
        self._put(a, lut, 2)
        for k in range(4):
            self._put(a + 2 + k, 0)
        for k, n in zip(places, names):
            self._put(a + 2 + k, glue_select(k, glue_index(g // 12, n)))

    @kept
    def fsm(self, f, inputs, rows):
        """rows: state -> (wait for, next, outputs) or (wait for, check, yes, no, outputs).
        Signals are named as in inputs; outputs is a 4-bit number, bit k = fsm<f>.<k>.
        The first state is where it starts. An FSM has 8 inputs and 64 rows; fsm_table says
        when a table needs more rows than it has states, and one input for a constant 1."""
        table, inputs = fsm_table(rows)[0], fsm_inputs(inputs, rows)
        if len(inputs) > 8 or len(table) > 64:
            raise ValueError(f"FSM {f} has 8 inputs and 64 rows; this table needs {len(inputs)} and {len(table)}")
        sel = 0x240 + 0x80 * f if f < 2 else 0x270 + 0x80 * (f - 2) if f < 4 else 0x320
        block = f if f < 2 else f - 2
        numbers = [self._local("fsm.in", block, 1, name) for name in inputs]
        places = fsm_places(block, inputs)
        if places is None:
            raise ValueError(f"fsm{f}: {inputs} compete for the same inputs, number some units differently")
        for k in range(8):
            self._put(sel + k, numbers[places.index(k)] if k in places else 0)
        at = dict(zip(inputs, places))
        for r, (wait, check, target, out) in enumerate(table):
            word = at[wait] << 13 | at[check] << 10 | target << 4 | out
            self._put(ROWS + 0x80 * f + 2 * r, word >> 8)
            self._put(ROWS + 0x80 * f + 2 * r + 1, word & 0xFF)
        self.regs[RUN] = self.regs.get(RUN, 0) | 1 << f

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
        """In the order that keeps a half-written setup quiet. The FSM tables go first, and
        the run bits after every unit's inputs, so an FSM starts with its table and its
        inputs in place. A GLUE gets its inputs first
        and its LUT later: with the LUT still 0 it stays low, but a finished LUT on unset
        inputs, which read 0, could start something. Then the counters, once everything
        they feed is ready, in the order cnt() was called: give a counter that keeps another one
        from running out first. Pin enables go last, so no pin drives before its logic has settled."""
        given = {a: i for i, a in enumerate(self.regs)}

        def turn(a):
            if a >= ROWS:
                return -1  # FSM rows
            if a < 0x60 or 0xC0 <= a < 0xE0:
                return 2  # CNT
            if (0x80 <= a < 0xA0 or 0xE8 <= a < 0xF0) and a % 4 == 2 or 0xA0 <= a < 0xA8:
                return 3  # PIN enable, OUT
            return 0x100 <= a < 0x200 and a % 8 < 2  # GLUE LUT
        return sorted(self.regs.items(), key=lambda w: (turn(w[0]), given[w[0]] if turn(w[0]) == 2 else w[0]))


# ---- host port messages (src/host_port.sv): one list of bytes per CS-low period ----

def set_registers(writes):
    """Runs of neighbouring addresses share one message. FSM rows (addresses from ROWS on) go
    with the command that loads a table from its row 0."""
    messages, following = [], None
    for addr, byte in writes:
        if addr != following:
            if addr < ROWS:
                messages.append([addr >> 8, addr & 0xFF])
            elif (addr - ROWS) % 0x80 == 0:
                messages.append([0x70 | (addr - ROWS) // 0x80])
            else:
                raise ValueError(f"FSM rows are loaded from row 0 on, not from {addr:#x}")
        messages[-1].append(byte)
        following = addr + 1
    return messages


def push(lane, data):
    return [0x10 | lane, *data]


def read(lane, count):
    """The reply to byte 0 is {tx_full, RX byte waiting}; the data follows."""
    return [0x20 | lane] + [0] * count


def _lanes(command, lanes):
    """One message reaches lanes 0-3 together, or lane 4."""
    if 4 in lanes:
        if set(lanes) != {4}:
            raise ValueError("lane 4 needs a message of its own")
        return [command | 0x81]
    return [command | sum(1 << n for n in lanes)]


def go(*lanes):
    return _lanes(0x30, lanes)


def clear_tx(*lanes):
    return _lanes(0x40, lanes)


def clear_rx(*lanes):
    return _lanes(0x50, lanes)


def status():
    """Reply bytes 1 and 2: {tx_full, tx_empty}, {rx_full, rx_empty} of lanes 0-3.
    Byte 3, if asked for with one more 0: {tx_full, tx_empty, rx_full, rx_empty} of lane 4."""
    return [0x60, 0, 0]
