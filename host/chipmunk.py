"""Turn named connections into Chipmunk register writes.

    c = Config()
    c.cnt(0, period=29, start="go0", en="glue2")
    c.glue(0, lambda tick, sck: sck ^ tick, "cnt0", "glue0")
    c.pin(0, out="glue0", oe="1")
    c.writes()  -> [(address, byte), ...]: stop, settings, start, pins on
    set_registers(c.writes())  -> SPI messages for the host port

Signals: 0 1 cnt<0-17> (tick) shr<0-5> (dout) glue<0-35> fsm<0-4>.<0-3>
pin<0-7>.level/.rise/.fall in<0-4>.level/.rise/.fall txempty<0-5> rxfull<0-5> go<0-5>
cross<0-8> crc crczero match<0-5> (SHR's bits equal its match value)

The chip has three blocks, and a unit only hears its own block: UNITS says how many of each
kind a block has, and they are numbered through, so block 1 begins with CNT 6, GLUE 12, SHR 2,
FSM 2, PIN 3, OUT 3 and IN 2. GLUEs also hear the CROSS wires of the other two blocks; block b
sends 3b to 3b+2. The CRC listens to block 0 and is heard by all.
Signal numbers, register map and commands mirror src/block.sv, src/fabric.sv and src/host_port.sv.
"""

import functools
import itertools
import re

UNITS = {"cnt": (6, 6, 6), "glue": (12, 12, 12), "shr": (2, 2, 2), "fsm": (2, 2, 1), "cross": (3, 3, 3),
         "pin": (3, 3, 2), "out": (3, 2, 2), "in": (2, 2, 1)}
LANE = ("go", "txempty", "rxfull", "match")  # signals numbered like the SHRs
# kind of signal -> its first select number
SELECT = {"0": 0, "1": 1, "glue": 2, "cnt": 14, "go": 20, "rise": 22, "fall": 28, "level": 34, "fsm": 40,
          "shr": 48, "txempty": 50, "rxfull": 52, "crc": 54, "crczero": 55, "match": 56, "cross": 58}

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


def locate(kind, n):
    """Unit n of a kind -> (its block, its number in the block)."""
    i = n
    for block, count in enumerate(UNITS[kind]):
        if 0 <= i < count:
            return block, i
        i -= count
    raise ValueError(f"no such unit {kind}{n}")


def first(kind, block):
    """The number of a block's first unit of a kind."""
    return sum(UNITS[kind][:block])


def parse(name):
    """'pin3.fall' -> ('fall', 'pin', 3, 0), 'fsm1.2' -> ('fsm', 'fsm', 1, 2): the kind of
    signal, the unit it comes from and, for an FSM, which output."""
    name = str(name)
    if m := re.fullmatch(r"(pin|in)(\d+)\.(level|rise|fall)", name):
        found = m[3], m[1], int(m[2]), 0
    elif m := re.fullmatch(r"fsm(\d+)\.([0-3])", name):
        found = "fsm", "fsm", int(m[1]), int(m[2])
    elif m := re.fullmatch(r"(cnt|shr|glue|cross|go|txempty|rxfull|match)(\d+)", name):
        found = m[1], "shr" if m[1] in LANE else m[1], int(m[2]), 0
    elif name in ("0", "1", "crc", "crczero"):
        return name, None, 0, 0
    else:
        raise ValueError(f"unknown signal {name!r}")
    locate(found[1], found[2])
    return found


def owner(name):
    """The unit a signal comes from, as in 'shr2' for match2 and 'crc' for crczero; None for a constant."""
    kind, unit, n, _ = parse(name)
    return f"{unit}{n}" if unit else "crc" if kind in ("crc", "crczero") else None


def signal(block, name):
    """The number a signal has in this block, or an error if the block does not hear it."""
    kind, unit, n, k = parse(name)
    if unit is None:
        return SELECT[kind]
    home, i = locate(unit, n)
    if kind == "cross":
        if home == block:
            raise ValueError(f"block {block} does not hear its own {name}")
        return SELECT[kind] + 3 * (home - (home > block)) + i
    if home != block:
        raise ValueError(f"{name} is not heard in block {block}, use a CROSS wire and a GLUE")
    place = {"fsm": 4 * i + k, "in": 4 + i}.get(unit, i)  # INs come after places for four PINs
    return SELECT[kind] + place


def glue_reach(i):
    """The two inputs of a GLUE that are offered signal i."""
    return i % 4, (i + 1 + i // 4 % 3) % 4


def glue_select(k, i):
    """Select number that puts signal i on GLUE input k: its place among those k is offered."""
    return sum(k in glue_reach(j) for j in range(i))


def fsm_reach(i):
    """The three inputs of an FSM that are offered signal i."""
    return i % 8, (i + 1) % 8, (i + 3) % 8


def seats(wanted):
    """An input for each signal, all different, from the inputs that reach it; None if there is
    no way. wanted: one tuple of inputs per signal."""
    taken = {}  # input -> signal

    def seat(s, tried):
        for k in wanted[s]:
            if k not in tried:
                tried.add(k)
                if k not in taken or seat(taken[k], tried):
                    taken[k] = s
                    return True
        return False
    if all(seat(s, set()) for s in range(len(wanted))):
        return [next(k for k in taken if taken[k] == s) for s in range(len(wanted))]


def glue_places(block, names):
    """Which GLUE input each signal goes to, or None if they compete for the same ones."""
    return seats([glue_reach(signal(block, n)) for n in names])


def fsm_places(block, names):
    """Which FSM input each signal goes to, or None if they compete for the same ones."""
    return seats([fsm_reach(signal(block, n)) for n in names])


def fsm_inputs(inputs, rows):
    """The signals an FSM's inputs must carry for this table: those named, and a constant 1
    if the layout needs a jump row. Config.fsm and host/place.py both ask here, so the placer
    numbers the units for the inputs that will really be used."""
    return list(inputs) + ["1"] * (fsm_table(rows)[1] and "1" not in inputs)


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


# ---- registers ----
SIZE = {"cnt": 8, "shr": 8, "glue": 8, "fsm": 8, "pin": 4, "out": 1, "cross": 1}
PAGE = {"cnt": 0x00, "shr": 0x30, "glue": 0x40, "fsm": 0xA0, "pin": 0xB0, "out": 0xC0, "cross": 0xC8}
RUN = 0x300   # bit b: block b runs
CRC = 0x308
ROWS = 0x400  # row r of FSM f: its high byte at rows_address(f) + 2 r, its low byte after it


def address(kind, n):
    """The first register of unit n."""
    block, i = locate(kind, n)
    return 0x100 * block + PAGE[kind] + SIZE[kind] * i


def rows_address(f):
    block, i = locate("fsm", f)
    return ROWS + 0x100 * block + 0x80 * i


def kept(method):
    """Remember the call, so that place.py can repeat it with other units. A unit is set once."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        name = method.__name__
        unit = "crc" if name == "crc" else f"{name}{args[0]}"
        if unit in self.blocks:
            raise ValueError(f"{unit} is already in use")
        block = 0 if name == "crc" else locate(name, args[0])[0]
        method(self, *args, **kwargs)
        self.blocks[unit] = block
        self.calls.append((name, args, kwargs))
    return wrapper


def number(what, value, bits):
    if not 0 <= value < 1 << bits:
        raise ValueError(f"{what} is {value}, but has {bits} bits")
    return value


class Config:
    def __init__(self):
        self.regs = {}
        self.calls = []
        self.blocks = {}  # unit -> its block

    def _put(self, addr, value, size=1):
        for i in range(size):
            self.regs[addr + i] = value >> (8 * i) & 0xFF

    def _local(self, port, unit, block, name):
        """Select number for an input with a short list, or an error if it is not offered."""
        kind, _, n, _ = parse(name)
        ok = kind == "0" or kind in OFFERS[port]
        if kind == port.split(".")[0] and "partner" in OFFERS[port]:
            ok = n == unit ^ 1 and (port != "cnt.en" or unit % 2 == 1)
        if not ok:
            raise ValueError(f"{port} of unit {unit} does not offer {name}")
        return signal(block, name)

    @kept
    def cnt(self, c, period, start_value=0, start="0", en="0"):
        """Ticks every period + 1 clocks of en; start loads start_value. From a start_value above
        the period it runs up through 65535 to 0 first."""
        a, block = address("cnt", c), locate("cnt", c)[0]
        self._put(a, number(f"cnt{c}: period", period, 16), 2)
        self._put(a + 2, number(f"cnt{c}: start_value", start_value, 16), 2)
        self._put(a + 4, self._local("cnt.start", c, block, start))
        self._put(a + 5, self._local("cnt.en", c, block, en))

    @kept
    def shr(self, s, lsb_first=0, start_bit=0, load="0", shift="0", din="0", push="0", link=None,
            match=None, mask=0xFF):
        """link=r feeds TX FIFO s from RX FIFO r, of any block, instead of from the host.
        match=v makes the signal match<s> 1 while the SHR's bits that mask picks equal v's.
        The bits are numbered as in the byte the host reads or queues."""
        a, block = address("shr", s), locate("shr", s)[0]
        if link is not None:
            locate("shr", link)
            for kind, args, kw in self.calls:
                if kind == "shr" and kw.get("link") == link:
                    raise ValueError(f"RX FIFO {link} already feeds TX FIFO {args[0]}")
        self._put(a, lsb_first | start_bit << 1 | (0 if link is None else 4 | link << 4))
        for i, (port, name) in enumerate([("load", load), ("shift", shift), ("din", din), ("push", push)]):
            self._put(a + 1 + i, self._local(f"shr.{port}", s, block, name))
        if match is not None:
            self._put(a + 5, number(f"shr{s}: match", match, 8))
            self._put(a + 6, number(f"shr{s}: mask", mask, 8))

    @kept
    def pin(self, p, out="0", oe="0", open_drain=0, idle_high=0):
        """idle_high says that the wire must not be low before the start, for a chip select say:
        place.py then does not move it to an OUT."""
        a, block = address("pin", p), locate("pin", p)[0]
        self._put(a, open_drain)
        self._put(a + 1, self._local("pin.out", p, block, out))
        self._put(a + 2, self._local("pin.oe", p, block, oe))

    @kept
    def out(self, o, out):
        """A pin that only drives. It is low until the start, so give a wire that must
        idle high before that, such as an SPI chip select, a PIN instead."""
        self._put(address("out", o), self._local("pin.out", o, locate("out", o)[0], out))

    @kept
    def cross(self, x, glue):
        """Take a GLUE to the GLUEs of both other blocks, one clock later."""
        self._put(address("cross", x), self._local("cross", x, locate("cross", x)[0], glue))

    @kept
    def glue(self, g, fn, *names):
        """fn takes one 0/1 argument per name; its truth table becomes the LUT."""
        a, block = address("glue", g), locate("glue", g)[0]
        places = glue_places(block, names)
        if places is None:
            raise ValueError(f"glue{g}: {names} compete for the same inputs, number some units differently")
        lut = 0
        for v in range(16):
            lut |= (int(fn(*(v >> k & 1 for k in places))) & 1) << v
        self._put(a, lut, 2)
        for k in range(4):
            self._put(a + 2 + k, 0)
        for k, n in zip(places, names):
            self._put(a + 2 + k, glue_select(k, signal(block, n)))

    @kept
    def fsm(self, f, inputs, rows):
        """rows: state -> (wait for, next, outputs) or (wait for, check, yes, no, outputs).
        Signals are named as in inputs; outputs is a 4-bit number, bit k = fsm<f>.<k>.
        The first state is where it starts. An FSM has 8 inputs and 64 rows; fsm_table says
        when a table needs more rows than it has states, and one input for a constant 1."""
        a, block = address("fsm", f), locate("fsm", f)[0]
        table, inputs = fsm_table(rows)[0], fsm_inputs(inputs, rows)
        if len(inputs) > 8 or len(table) > 64:
            raise ValueError(f"FSM {f} has 8 inputs and 64 rows; this table needs {len(inputs)} and {len(table)}")
        numbers = [self._local("fsm.in", f, block, name) for name in inputs]
        places = fsm_places(block, inputs)
        if places is None:
            raise ValueError(f"fsm{f}: {inputs} compete for the same inputs, number some units differently")
        for k in range(8):
            self._put(a + k, numbers[places.index(k)] if k in places else 0)
        at = dict(zip(inputs, places))
        for r, (wait, check, target, out) in enumerate(table):
            word = at[wait] << 13 | at[check] << 10 | target << 4 | out
            self._put(rows_address(f) + 2 * r, word >> 8)
            self._put(rows_address(f) + 2 * r + 1, word & 0xFF)

    @kept
    def crc(self, poly, width, ones=0, invert=0, clear="0", en="0", send="0", din="0"):
        """poly as in the tables (CAN is 0x4599, width 15), not the reversed form.
        It listens to signals of block 0."""
        if not (1 <= width <= 16 and poly >> width == 0 and poly & 1):
            raise ValueError(f"not a CRC-{width} polynomial: {poly:#x}")
        self._put(CRC, poly << (16 - width), 2)
        self._put(CRC + 2, ones | invert << 1)
        for i, (port, name) in enumerate([("clear", clear), ("en", en), ("send", send), ("din", din)]):
            self._put(CRC + 3 + i, self._local(f"crc.{port}", 0, 0, name))

    def writes(self):
        """Stop, all settings, start the blocks in use, switch the pins on. While the blocks stand
        still the order does not matter. The pins come after the start, because a GLUE that rests
        at 1 begins at 0: a pin that was on by then would show it for a clock or two.
        Every register that this configuration does not use is set to 0, so nothing is left of the one before:
        a link, say, would go on taking bytes. Bytes that wait in a FIFO stay: clear_tx and clear_rx drop them."""
        run = sum(1 << b for b in set(self.blocks.values()))
        pins = {address(k, n) + 2 * (k == "pin") for k in ("pin", "out") for n in range(sum(UNITS[k]))}
        used = PAGE["cross"] + max(UNITS["cross"])
        regs = dict.fromkeys([0x100 * b + a for b in range(len(UNITS["cnt"])) for a in range(used)]
                             + list(range(CRC, CRC + 7)), 0)
        regs |= {a: v for a, v in self.regs.items() if a not in pins}
        return ([(RUN, 0)] + sorted(regs.items()) + [(RUN, run)]
                + sorted((a, v) for a, v in self.regs.items() if a in pins))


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
    locate("shr", lane)
    return [1 << 5 | lane, *data]


def read(lane, count):
    """The reply to byte 0 is {any RX overflow, 0, RX byte waiting[5:0]}, as CS falls; the data follows.

    A byte that arrives during byte 0 is given and removed all the same. To wait for bytes, ask with count 0 until the bit is 1.
    """
    locate("shr", lane)
    return [2 << 5 | lane] + [0] * count


def _mask(lanes):
    for n in lanes:
        locate("shr", n)  # raises if there is no such lane
    return sum(1 << n for n in set(lanes))


def go(*lanes):
    return [3 << 5, _mask(lanes)]


def clear_tx(*lanes):
    return [4 << 5, _mask(lanes)]


def clear_rx(*lanes):
    """Clears their overflow flags too."""
    return [5 << 5, _mask(lanes)]


def status():
    """Reply bytes 1 to 4, a bit per lane: TX empty, TX full, RX full, RX overflowed."""
    return [6 << 5, 0, 0, 0, 0]
