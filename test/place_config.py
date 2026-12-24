"""Random sets of protocols in random places, for place_tb.sv: setting up must stay quiet
whatever the units are called. 3ffff ends each set."""
import random

from protocols import PROTOCOLS  # puts host/ on the path
from chipmunk import Config
from place import NoRoom, place


def unnamed_one():
    """The library gives an FSM a constant 1 when its table needs jump rows, and the placer has
    to count that input. Here the CAN receiver, whose FSM then has all 8 in use, leaves the 1
    to the library: placing it next to anything used to end in the library's error."""
    tight = Config()
    for kind, args, kw in PROTOCOLS["can_ack"].calls:
        if kind == "fsm":
            args = (args[0], [s for s in args[1] if s != "1"], args[2])
        getattr(tight, kind)(*args, **kw)
    assert tight.writes() == PROTOCOLS["can_ack"].writes()
    for other in ("uart_send", "uart_receive", "spi", "spi_target", "i2c"):
        for seed in range(3):
            place({"tight": tight, other: PROTOCOLS[other]}, seed=seed)


if __name__ == "__main__":
    unnamed_one()
    rng = random.Random(1)
    sets = 0
    while sets < 40:
        names = rng.sample(sorted(PROTOCOLS), rng.choice((3, 4, 5)))
        try:
            chip, where = place({n: PROTOCOLS[n] for n in names}, seed=sets)
        except NoRoom:
            continue
        for n in names:  # an OUT is low before the start
            for kind, args, kw in PROTOCOLS[n].calls:
                assert not kw.get("idle_high") or where[n][f"pin{args[0]}"].startswith("pin"), (n, where[n])
        sets += 1
        for addr, byte in chip.writes():
            print(f"{addr:03x}{byte:02x}")
        print("3ffff")
