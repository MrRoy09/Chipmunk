"""Put several protocols on the chip at once.

    chip, where = place({"spi": SPI, "i2c": I2C, ...})     each a Config that uses one block
    where["spi"]["pin3"]   -> "out1", where["spi"]["shr0"] -> "shr2", ...

It moves each protocol to free units and gives a new Config, or raises NoRoom. A pin that
only drives may become an OUT and one that only listens an IN. FIFOs and go keep the number
of their SHR. This only chooses the numbers: Config checks every connection as usual.
"""

import itertools
import random
import re
from collections import Counter

from chipmunk import PADS, Config, fsm_inputs, fsm_places, glue_places

PER_HALF = {"cnt": 6, "glue": 12, "shr": 2, "fsm": 1, "small": 1, "pin": 4, "out": 3, "in": 2}
THIRD = {"cnt": 4, "glue": 8, "shr": 1, "fsm": 0, "small": 1, "pin": 2, "out": 1, "in": 1}
SIZE = [PER_HALF, PER_HALF, THIRD]  # numbered like a half, but with fewer of each
SIGNAL = re.compile(r"(cnt|glue|shr|fsm|pin|in|go|txempty|rxfull|match)(\d+)")
LANE = ("go", "txempty", "rxfull", "match")  # numbered like the SHRs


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
            if kind == "fsm":  # either FSM of a block will do; "small" is its second one (FSM 2 to 4)
                self.choice[f"fsm{args[0]}"] = ["small", "fsm"] if len(args[2]) <= 8 else ["fsm", "small"]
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
            new[u] = f"fsm{2 + free[kind].pop()}" if kind == "small" else f"{kind}{free[kind].pop()}"
        return new

    def settle(self, half, new, free, rng, steps=300):
        """Swap numbers until no GLUE or FSM has signals that compete for its inputs, or None."""
        groups = [(glue_places, args[2:]) if kind == "glue" else (fsm_places, tuple(fsm_inputs(*args[1:])))
                  for kind, args, _ in self.calls if kind in ("glue", "fsm")]
        paired = {f"cnt{2 * p + i}" for p in self.pairs for i in (0, 1)}

        def stuck(new):
            return [names for places, names in groups if places(half, renamed(names, new)) is None]
        bad = stuck(new)
        for _ in range(steps):
            if not bad:
                return new
            name = SIGNAL.match(rng.choice([s for s in rng.choice(bad) if SIGNAL.match(s)]))
            unit = f"shr{name[2]}" if name[1] in LANE else name[0]
            kind, a = re.fullmatch(r"([a-z]+)(\d+)", new[unit]).groups()
            if kind == "fsm":
                continue  # nothing to swap with
            a, b = int(a), rng.randrange(SIZE[half][kind]) + PER_HALF[kind] * half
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
            if kind == "crc":
                chip.crc(*args, **renamed(kw, new))
                continue
            unit = SIGNAL.sub(lambda m: new[m[0]], f"{kind}{args[0]}") if kind != "out" else new[f"out{args[0]}"]
            kind, n = re.fullmatch(r"([a-z]+)(\d+)", unit).groups()
            kw = renamed(kw, new)
            if kind == "out":
                kw = {"out": kw["out"]}
            getattr(chip, kind)(int(n), *renamed(args[1:], new), **kw)


def fill(half, mine, rng, lent=(), orders=12, tries=4):
    """Numbers for all protocols of one block, without the lent pins: name -> {old: new}, or None. Those with CNT pairs
    and pins that go both ways first, while there is most choice; if that fails, any order."""
    order = sorted(mine, key=lambda n: (-len(mine[n].pairs), -mine[n].count["pin"]))
    for _ in range(orders):
        free = {k: {n * half + i for i in range(SIZE[half][k]) if f"{k}{n * half + i}" not in lent}
                for k, n in PER_HALF.items()}
        where = {}
        for name in order:
            for _ in range(tries):
                new = mine[name].numbers(free, rng)
                new = new and mine[name].settle(half, new, free, rng)
                if new:
                    break
            else:
                break
            where[name] = new
            for unit in new.values():
                kind, n = re.fullmatch(r"([a-z]+)(\d+)", unit).groups()
                if kind == "fsm" and int(n) >= 2:
                    kind, n = "small", int(n) - 2
                free[kind].remove(int(n))
        if len(where) == len(mine):
            return where
        order = rng.sample(order, len(order))
    return None


def place(configs, seed=0):
    rng = random.Random(seed)
    protocols = {name: Protocol(c) for name, c in configs.items()}
    if sum(p.crc for p in protocols.values()) > 1:
        raise NoRoom("there is one CRC")
    failed = set()  # groups that did not fit in a block, so they are tried once
    for blocks in sorted(itertools.product((0, 1, 2), repeat=len(protocols)), key=lambda b: b.count(2)):
        if any(p.crc and b for p, b in zip(protocols.values(), blocks)):
            continue
        where, lent = {}, set()
        for h in (2, 0, 1):  # the third block first, because it borrows pads from the halves
            mine = {n: p for (n, p), at in zip(protocols.items(), blocks) if at == h}
            total = sum((p.count for p in mine.values()), Counter())
            size = SIZE[h]
            if (any(total[k] > size[k] for k in ("cnt", "glue", "shr", "fsm", "pin"))
                    or total["fsm"] + total["small"] > size["fsm"] + size["small"]
                    or sum(total[k] for k in ("pin", "out", "in")) > size["pin"] + size["out"] + size["in"]):
                break
            gone = {u for u in lent if int(re.search(r"\d+", u)[0]) // PER_HALF[u.rstrip("0123456789")] == h}
            group = (h if gone or h == 2 else 0, *sorted(mine), *sorted(gone))
            found = None if group in failed else fill(h, mine, rng, gone)
            if found is None:
                failed.add(group)
                break
            where |= found
            if h == 2:
                lent = {PADS[u] for new in found.values() for u in new.values() if u in PADS}
        if len(where) == len(protocols):
            chip = Config()
            for name in where:
                protocols[name].add(chip, where[name])
            return chip, where
    raise NoRoom(", ".join(configs))
