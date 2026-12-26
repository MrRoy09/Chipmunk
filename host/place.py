"""Put several protocols on the chip at once.

    chip, where = place({"spi": SPI, "i2c": I2C, ...})     each a Config that uses one block
    where["spi"]["pin0"]   -> "out1", where["spi"]["shr0"] -> "shr2", ...

It moves each protocol to free units and gives a new Config, or raises NoRoom. A pin that
only drives may become an OUT, unless it is marked idle_high, and one that only listens an IN. FIFOs and go keep the number
of their SHR. This only chooses the numbers: Config checks every connection as usual.
Protocols placed together do not disturb each other: formal/isolation.py proves it for units
that strangers() finds no ties to.
"""

import itertools
import random
import re
from collections import Counter

from chipmunk import LANE, UNITS, Config, first, fsm_inputs, fsm_places, glue_places, locate, owner

KINDS = ("cnt", "glue", "shr", "fsm", "pin", "out", "in")
SIGNAL = re.compile(r"(cnt|glue|shr|fsm|pin|in|go|txempty|rxfull|match)(\d+)")


class NoRoom(ValueError):
    pass


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from strings(v)


def renamed(x, new):
    """x with every signal name in it changed; FSM state names are left alone."""
    if isinstance(x, str):
        m = SIGNAL.match(x)
        if not m or not re.fullmatch(r"(\.\w+)?", x[m.end():]):
            return x
        if m[1] in LANE:
            return m[1] + new[f"shr{m[2]}"][3:]
        return new[m[0]] + x[m.end():]
    if isinstance(x, dict):
        return {k: renamed(v, new) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return type(x)(renamed(v, new) for v in x)
    return x


class Protocol:
    def __init__(self, config):
        self.calls = config.calls
        heard = {m[0] for m in map(SIGNAL.fullmatch, (s.split(".")[0] for s in strings([c[1:] for c in self.calls]))) if m}
        self.units = {re.sub("|".join(LANE), "shr", u) for u in heard}
        self.units |= {f"{kind}{args[0]}" for kind, args, _ in self.calls if kind != "crc"}
        self.crc = any(kind == "crc" for kind, _, _ in self.calls)
        # Which kinds of unit will do for each one, best first
        self.choice = {}
        pins = {args[0]: kw for kind, args, kw in self.calls if kind == "pin"}
        for u in self.units:
            kind, n = re.fullmatch(r"([a-z]+)(\d+)", u).groups()
            self.choice[u] = [kind]
            if kind == "pin" and int(n) not in pins:
                self.choice[u] = ["in", "pin"]
            elif kind == "pin" and u not in heard:
                kw = pins[int(n)]
                if str(kw.get("oe")) == "1" and not kw.get("open_drain") and not kw.get("idle_high"):
                    self.choice[u] = ["out", "pin"]
            elif kind in ("in", "out"):
                self.choice[u] = [kind, "pin"]
        # CNTs that count or start on their partner's tick have to stay next to it
        self.pairs = {args[0] // 2 for kind, args, kw in self.calls
                      if kind == "cnt" and f"cnt{args[0] ^ 1}" in (kw.get("start"), kw.get("en"))}
        self.count = Counter(c[0] for c in self.choice.values())

    def numbers(self, free, rng):
        """A random choice among the free units of a block: old name -> new name, or None."""
        free = {kind: rng.sample(sorted(units), len(units)) for kind, units in free.items()}
        new = {}
        for pair in self.pairs:
            spot = next((n for n in free["cnt"] if n % 2 == 0 and n + 1 in free["cnt"]), None)
            if spot is None:
                return None
            for i in (0, 1):
                new[f"cnt{2 * pair + i}"] = f"cnt{spot + i}"
                free["cnt"].remove(spot + i)
        for u in sorted(self.units - set(new), key=lambda u: (len(self.choice[u]), u)):
            kind = next((k for k in self.choice[u] if free[k]), None)
            if kind is None:
                return None
            new[u] = f"{kind}{free[kind].pop()}"
        return new

    def settle(self, block, new, free, rng, steps=300):
        """Swap numbers until no GLUE or FSM has signals that compete for its inputs, or None."""
        groups = [(glue_places, args[2:]) if kind == "glue" else (fsm_places, tuple(fsm_inputs(*args[1:])))
                  for kind, args, _ in self.calls if kind in ("glue", "fsm")]
        paired = {f"cnt{2 * p + i}" for p in self.pairs for i in (0, 1)}

        def stuck(new):
            return [names for places, names in groups if places(block, renamed(names, new)) is None]
        bad = stuck(new)
        for _ in range(steps):
            if not bad:
                return new
            name = SIGNAL.match(rng.choice([s for s in rng.choice(bad) if SIGNAL.match(s)]))
            unit = f"shr{name[2]}" if name[1] in LANE else name[0]
            kind, a = re.fullmatch(r"([a-z]+)(\d+)", new[unit]).groups()
            a, b = int(a), rng.randrange(UNITS[kind][block]) + first(kind, block)
            mine = {v: u for u, v in new.items()}
            swap = {a: b, b: a}
            if {mine.get(f"{kind}{n}") for n in (a, b)} & paired:  # partners move together
                swap = {a & ~1: b & ~1, a | 1: b | 1, b & ~1: a & ~1, b | 1: a | 1}
            if any(n not in free[kind] and f"{kind}{n}" not in mine for n in swap):
                continue  # another protocol has it
            trial = {**new, **{mine[f"{kind}{n}"]: f"{kind}{to}" for n, to in swap.items() if f"{kind}{n}" in mine}}
            still = stuck(trial)
            if len(still) <= len(bad) or rng.random() < 0.03:
                new, bad = trial, still
        return None if bad else new

    def add(self, chip, new):
        for kind, args, kw in self.calls:
            kw = renamed(kw, new)
            if kind == "crc":
                chip.crc(*args, **kw)
                continue
            was, (kind, n) = kind, re.fullmatch(r"([a-z]+)(\d+)", new[f"{kind}{args[0]}"]).groups()
            args = renamed(args[1:], new)
            if was == "pin" and kind == "out":
                args, kw = (), {"out": args[0] if args else kw["out"]}
            elif was == "out" and kind == "pin":
                kw["oe"] = 1
            getattr(chip, kind)(int(n), *args, **kw)


def move(chip, config, block, **pads):
    """Add config to chip in this block. Every unit keeps its place in the block, so nothing
    can clash that did not before. pads gives pins another place, as in pin0="out3".
    link= is not changed: it names the RX FIFO on the whole chip."""
    protocol = Protocol(config)
    new = {}
    for u in protocol.units:
        kind, n = re.fullmatch(r"([a-z]+)(\d+)", u).groups()
        new[u] = pads.get(u) or f"{kind}{first(kind, block) + locate(kind, int(n))[1]}"
    protocol.add(chip, new)


def fill(block, mine, rng, orders=12, tries=4):
    """Numbers for all protocols of one block: name -> {old: new}, or None. Those with CNT pairs
    and pins that go both ways first, while there is most choice; if that fails, any order."""
    order = sorted(mine, key=lambda n: (-len(mine[n].pairs), -mine[n].count["pin"]))
    for _ in range(orders):
        free = {k: set(range(first(k, block), first(k, block) + UNITS[k][block])) for k in KINDS}
        where = {}
        for name in order:
            for _ in range(tries):
                new = mine[name].numbers(free, rng)
                new = new and mine[name].settle(block, new, free, rng)
                if new:
                    break
            else:
                break
            where[name] = new
            for unit in new.values():
                kind, n = re.fullmatch(r"([a-z]+)(\d+)", unit).groups()
                free[kind].remove(int(n))
        if len(where) == len(mine):
            return where
        order = rng.sample(order, len(order))
    return None


def strangers(chip, units):
    """The ties between these units and all others: [(unit, what it names)]. If there are none, the rules
    "listen" and "link" of formal/isolation.py hold, and nothing the others do reaches these units."""
    ties = []
    for kind, args, kw in chip.calls:
        unit = "crc" if kind == "crc" else f"{kind}{args[0]}"
        for name in strings([args[1:], kw]) if unit in units else ():
            try:
                source = owner(name)
            except ValueError:  # the name of an FSM's state
                continue
            if source and source not in units:
                ties.append((unit, name))
        link = kw.get("link")
        if link is not None and (unit in units) != (f"shr{link}" in units):
            ties.append((unit, f"link={link}"))
    return ties


def place(configs, seed=0):
    rng = random.Random(seed)
    protocols = {name: Protocol(c) for name, c in configs.items()}
    if sum(p.crc for p in protocols.values()) > 1:
        raise NoRoom("there is one CRC")
    done = {}  # (block, the protocols in it) -> their numbers, or None if they did not fit
    for blocks in itertools.product((0, 1, 2), repeat=len(protocols)):
        if any(p.crc and b for p, b in zip(protocols.values(), blocks)):
            continue
        where = {}
        for b in (0, 1, 2):
            mine = {n: p for (n, p), at in zip(protocols.items(), blocks) if at == b}
            total = sum((p.count for p in mine.values()), Counter())
            size = {k: UNITS[k][b] for k in KINDS}
            if (any(total[k] > size[k] for k in ("cnt", "glue", "shr", "fsm", "pin"))
                    or sum(total[k] for k in ("pin", "out", "in")) > size["pin"] + size["out"] + size["in"]):
                break
            group = (b, *sorted(mine))
            if group not in done:
                done[group] = fill(b, mine, rng)
            if done[group] is None:
                break
            where |= done[group]
        if len(where) == len(protocols):
            chip = Config()
            for name in where:
                protocols[name].add(chip, where[name])
            for name in where:
                ties = strangers(chip, {*where[name].values(), *["crc"] * protocols[name].crc})
                assert not ties, (name, ties)
            return chip, where
    raise NoRoom(", ".join(configs))
