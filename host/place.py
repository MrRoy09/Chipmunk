"""Put several protocols on the chip at once.

    chip, where = place({"spi": SPI, "i2c": I2C, ...})     each a Config that uses one half
    where["spi"]["pin3"]   -> "out1", where["spi"]["shr0"] -> "shr2", ...

It moves each protocol to free units and gives a new Config, or raises NoRoom. A pin that
only drives may become an OUT and one that only listens an IN. FIFOs and go keep the number
of their SHR. This only chooses the numbers: Config checks every connection as usual.
"""

import itertools
import random
import re
from collections import Counter

from chipmunk import Config

PER_HALF = {"cnt": 6, "glue": 12, "shr": 2, "fsm": 1, "small": 1, "pin": 4, "out": 3, "in": 2}
SIGNAL = re.compile(r"(cnt|glue|shr|fsm|pin|in|go|txempty|rxfull)(\d+)")
LANE = ("go", "txempty", "rxfull")  # numbered like the SHRs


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
            kind, n = SIGNAL.match(u + "").groups() if not u.startswith("out") else ("out", u[3:])
            self.choice[u] = [kind]
            if kind == "pin" and int(n) not in pins:
                self.choice[u] = ["in", "pin"]
            elif kind == "pin" and u not in heard and str(pins[int(n)].get("oe")) == "1" and not pins[int(n)].get("open_drain"):
                self.choice[u] = ["out", "pin"]
        for kind, args, kw in self.calls:
            if kind == "fsm" and len(args[2]) <= 8:
                self.choice[f"fsm{args[0]}"] = ["small", "fsm"]
        # CNTs that count or start on their partner's tick have to stay next to it
        self.pairs = {args[0] // 2 for kind, args, kw in self.calls
                      if kind == "cnt" and f"cnt{args[0] ^ 1}" in (kw.get("start"), kw.get("en"))}
        self.count = Counter(c[0] for c in self.choice.values())

    def numbers(self, free, rng):
        """A random choice among the free units of a half: old name -> new name, or None."""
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
            new[u] = f"fsm{2 + free[kind].pop()}" if kind == "small" else f"{kind}{free[kind].pop()}"
        return new

    def add(self, chip, new):
        for kind, args, kw in self.calls:
            if kind == "crc":
                chip.crc(*args, **renamed(kw, new))
                continue
            unit = SIGNAL.sub(lambda m: new[m[0]], f"{kind}{args[0]}") if kind != "out" else new[f"out{args[0]}"]
            kind, n = re.fullmatch(r"([a-z]+)(\d+)", unit).groups()
            kw = renamed(kw, new)
            if kind == "out":
                kw = {"out": kw["out"]}
            getattr(chip, kind)(int(n), *renamed(args[1:], new), **kw)


def place(configs, seed=0, tries=200):
    rng = random.Random(seed)
    protocols = {name: Protocol(c) for name, c in configs.items()}
    for halves in itertools.product((0, 1), repeat=len(protocols)):
        if any(p.crc and h for p, h in zip(protocols.values(), halves)) or sum(p.crc for p in protocols.values()) > 1:
            continue
        chip, where = Config(), {}
        for h in (0, 1):
            mine = {n: p for (n, p), at in zip(protocols.items(), halves) if at == h}
            total = sum((p.count for p in mine.values()), Counter())
            if any(total[k] > PER_HALF[k] for k in ("cnt", "glue", "shr", "fsm", "pin")) or total["fsm"] + total["small"] > 2:
                break
            free = {k: set(range(n * h, n * (h + 1))) for k, n in PER_HALF.items()}
            # Those with CNT pairs and pins that go both ways first, while there is most choice.
            for name, p in sorted(mine.items(), key=lambda x: (-len(x[1].pairs), -x[1].count["pin"])):
                for _ in range(tries):
                    new = p.numbers(free, rng)
                    if new is None:
                        continue
                    trial = Config()
                    try:
                        p.add(trial, new)
                    except ValueError:  # signals that compete for the same GLUE inputs
                        continue
                    break
                else:
                    break
                p.add(chip, new)
                where[name] = new
                for unit in new.values():
                    kind, n = re.fullmatch(r"([a-z]+)(\d+)", unit).groups()
                    if kind == "fsm" and int(n) >= 2:
                        kind, n = "small", int(n) - 2
                    free[kind].remove(int(n))
        if len(where) == len(protocols):
            return chip, where
    raise NoRoom(", ".join(configs))
