"""Random sets of protocols in random places, for place_tb.sv: setting up must stay quiet
whatever the units are called. 3ffff ends each set."""
import random

from protocols import PROTOCOLS
from place import NoRoom, place

if __name__ == "__main__":
    rng = random.Random(1)
    sets = 0
    while sets < 40:
        names = rng.sample(sorted(PROTOCOLS), rng.choice((3, 4, 5)))
        try:
            chip, _ = place({n: PROTOCOLS[n] for n in names}, seed=sets)
        except NoRoom:
            continue
        sets += 1
        for addr, byte in chip.writes():
            print(f"{addr:03x}{byte:02x}")
        print("3ffff")
