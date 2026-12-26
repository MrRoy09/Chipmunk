"""Maple bus, the controller port of SEGA's Dreamcast: the chip is the console and asks a controller what it is, then
for its buttons. Two wires that take turns as clock and data, 2 Mbit/s; the two-wire player of test/pair_config.py.
It only asks; the controller's answer is not here."""
import waves
from pair_config import pair

c = pair(15, rest=1)  # 250 ns; a bit lasts two


def frame(command, words=()):
    """(A, B) levels. Each word goes out highest byte first."""
    data = [len(words), 0x00, 0x20, command] + [b for w in words for b in w.to_bytes(4, "big")]
    check = 0
    for b in data:
        check ^= b
    out = [(1, 1), (0, 1)] + [(0, 0), (0, 1)] * 4 + [(1, 1)]  # start: B falls four times while A is low
    out += [(1, 0)]
    for byte in data + [check]:
        for pair_ in range(4):
            a, b = byte >> 7 - 2 * pair_ & 1, byte >> 6 - 2 * pair_ & 1
            out += [(1, a), (0, a), (b, 1), (b, 0)]
    out += [(1, 0), (1, 1), (1, 0), (0, 0), (1, 0), (0, 0), (1, 0), (1, 1)]
    return out + [(1, 1)] * 40


levels = [(1, 1)] * 8 + frame(0x01) + frame(0x09, [0x00000001])
BENCH, FILES = "pair_player", {"zero": waves.pack([a for a, b in levels], 1), "one": waves.pack([b for a, b in levels], 1)}
RATE = 24_000_000
DECODE = "maple_bus:sdcka=0:sdckb=1"
WANT = ["Start pattern", "Size: 00", "SrcAP: 00", "DstAP: 20", "Cmd: 01", "Cksum: 21", "End pattern",
        "Start pattern", "Size: 01", "SrcAP: 00", "DstAP: 20", "Cmd: 09", "Data: 00", "Data: 00", "Data: 00", "Data: 01", "Cksum: 29", "End pattern"]
