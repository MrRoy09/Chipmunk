"""Numbers for the units of a design.

The wiring lets a GLUE or an FSM take a signal on some of its inputs only, so the numbers
decide whether a design fits. A Draft takes the calls a Config takes, with any numbers;
fit() then looks for GLUE and CNT numbers, inside the same block, that the wiring allows.
The numbers in a trial file are those of its Draft.
"""
import random

from chipmunk import Config
from place import renamed


class Draft:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args, **kwargs: self.calls.append((name, args, kwargs))


def fit(draft, tries=20000, seed=0):
    rng = random.Random(seed)
    same = {f"{kind}{n}": f"{kind}{n}" for kind in ("cnt", "glue", "shr", "fsm", "pin", "in", "out", "cross") for n in range(36)}
    new = dict(same)
    for _ in range(tries):
        c = Config()
        try:
            for name, args, kwargs in draft.calls:
                if name == "crc":
                    c.crc(*renamed(args, new), **renamed(kwargs, new))
                else:
                    unit = int(new[f"{name}{args[0]}"][len(name):])
                    getattr(c, name)(unit, *renamed(args[1:], new), **renamed(kwargs, new))
            return c
        except ValueError as e:
            why = e
        new = dict(same)
        for block in range(3):
            glues = list(range(12 * block, 12 * block + 12))
            new.update({f"glue{a}": f"glue{b}" for a, b in zip(glues, rng.sample(glues, 12))})
            for a, b in enumerate(rng.sample(range(3), 3)):  # an odd CNT stays with its even one
                for odd in (0, 1):
                    new[f"cnt{6 * block + 2 * a + odd}"] = f"cnt{6 * block + 2 * b + odd}"
    raise ValueError(f"no numbering fits: {why}")
