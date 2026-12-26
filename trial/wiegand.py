"""Wiegand: the chip is the card reader and sends two cards of 26 bits, pulses of 50 us, 1 ms apart.
The two-wire player of test/pair_config.py. (test/wiegand_config.py is the other side.)"""
import waves
from pair_config import pair

c = pair(3000, rest=1)


def card(facility, number):
    n = f"{facility:08b}{number:016b}"
    return [n[:12].count("1") & 1, *map(int, n), 1 ^ n[12:].count("1") & 1]


CARDS = [card(123, 12345), card(1, 54321)]
wires = [[1 if b is None or b != w else 0 for d in CARDS for b in [x for bit in d for x in [bit] + [None] * 19] + [None] * 400] for w in (0, 1)]
BENCH, FILES = "pair_player", {"zero": waves.pack(wires[0], 1), "one": waves.pack(wires[1], 1)}
RATE, TAIL = 100_000, 0.01
DECODE, MORE = "wiegand:d0=0:d1=1", ["-A", "wiegand=state"]
WANT = ["26 bits " + "".join(map(str, d)) for d in CARDS]
