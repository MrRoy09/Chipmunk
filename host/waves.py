"""Codes worked out by the host, for the wave player and recorder of test/wave_config.py.

Each code has CELL, the length of a cell in clocks of 60 MHz, a function that gives the levels
for the player and one that reads them back from a recording.

    python3 host/waves.py     checks them against known values and shaky timing
"""
import itertools
import random


def pack(levels, rest):
    """Levels to bytes for the player, filled up with the resting level."""
    levels = levels + [rest] * (-len(levels) % 8)
    return [sum(b << (7 - i) for i, b in enumerate(levels[n:n + 8])) for n in range(0, len(levels), 8)]


def unpack(data):
    return [b >> i & 1 for b in data for i in range(7, -1, -1)]


def runs(levels):
    return [(v, len(list(g))) for v, g in itertools.groupby(levels)]


def number(bits):
    return int("".join(map(str, bits)), 2)


# ---- RC-5 infrared remotes. Player with carrier=833 (36 kHz), rest 0; the receiver module inverts.

RC5_CELL = 53333 // 8  # an eighth of half a bit (889 us)


def rc5(address, command, toggle=0):
    if not (0 <= address < 32 and 0 <= command < 64):
        raise ValueError("5 bits of address and 6 of command")
    bits = f"11{toggle}{address:05b}{command:06b}"
    return [v for b in bits for v in ([0, 1] if b == "1" else [1, 0]) for _ in range(8)]


def rc5_read(levels):
    """(address, command, toggle) from the recording of a receiver module: light is 0."""
    halves = [1]  # the dark half that comes before the first edge
    for v, n in runs(levels):
        halves += [v] * min(round(n / 8), 3)
    halves = (halves + [1])[:28]
    if any(a == b for a, b in zip(halves[::2], halves[1::2])) or len(halves) < 28:
        raise ValueError("not RC-5")
    bits = [1 ^ b for b in halves[1::2]]
    if bits[:2] != [1, 1]:
        raise ValueError("not RC-5")
    return number(bits[3:8]), number(bits[8:]), bits[2]


# ---- SENT car sensors (SAE J2716), 3 us ticks. Rests high.

SENT_CELL = 180
SENT_LISTEN = 30  # for the recorder, with quiet=400


def sent_crc(nibbles):
    table = [0, 13, 7, 10, 14, 3, 9, 4, 1, 12, 6, 11, 15, 2, 8, 5]
    crc = 5
    for n in nibbles:
        crc = table[crc] ^ n
    return table[crc]


def sent(status, nibbles):
    """One frame, up to and with the low pulse that ends it."""
    out = []
    for ticks in (56, *(12 + n for n in (status, *nibbles, sent_crc(nibbles)))):
        out += [0] * 5 + [1] * (ticks - 5)
    return out + [0] * 5


def sent_read(levels, count=6):
    """All whole frames (status, nibbles) in a recording. The long first pulse sets the time."""
    falls = [i for i in range(len(levels)) if not levels[i] and (i == 0 or levels[i - 1])]
    gaps = [b - a for a, b in zip(falls, falls[1:])]
    frames = []
    for i in range(len(gaps) - count - 1):
        tick = gaps[i] / 56
        n = [round(g / tick) - 12 for g in gaps[i + 1:i + count + 3]]
        if len(n) == count + 2 and all(0 <= x < 16 for x in n) and sent_crc(n[1:-1]) == n[-1]:
            frames.append((n[0], n[1:-1]))
    return frames


# ---- HDMI-CEC. Player with open_drain=1, rest 1.

CEC_CELL = 6000  # 0.1 ms; the recorder needs quiet=50


def cec(data):
    """A message; data[0] is sender << 4 | receiver. The receiver pulls each acknowledge low."""
    if not 1 <= len(data) <= 16:
        raise ValueError("1 to 16 bytes")
    out = [0] * 37 + [1] * 8
    for i, byte in enumerate(data):
        for b in f"{byte:08b}{int(i == len(data) - 1)}1":
            out += [0] * 6 + [1] * 18 if b == "1" else [0] * 15 + [1] * 9
    return out


def cec_read(levels):
    """(bytes, acknowledged) of the message in a recording."""
    r = runs(levels)
    if r[0][0] or not 34 <= r[0][1] <= 40:
        raise ValueError("no start bit")
    lows = [n for v, n in r[2:] if not v]
    if len(lows) % 10 or not lows or any(not 3 <= n <= 18 for n in lows):
        raise ValueError("damaged message")
    bits = [int(n < 11) for n in lows]
    groups = [bits[i:i + 10] for i in range(0, len(bits), 10)]
    if [g[8] for g in groups] != [0] * (len(groups) - 1) + [1]:
        raise ValueError("damaged message")
    return [number(g[:8]) for g in groups], all(not g[9] for g in groups)


# ---- HDLC frames, also as NRZI for AX.25 packet radio. Rests at 1. Any cell; send only.

FLAG = [0, 1, 1, 1, 1, 1, 1, 0]


def hdlc_check(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = crc >> 1 ^ (0x8408 if crc & 1 else 0)
    return crc ^ 0xFFFF


def hdlc(data, nrzi=False):
    out, ones, check = FLAG * 2, 0, hdlc_check(data)
    for byte in (*data, check & 255, check >> 8):
        for i in range(8):
            b = byte >> i & 1
            out = out + [b]
            ones = ones + 1 if b else 0
            if ones == 5:
                out, ones = out + [0], 0
    out = out + FLAG
    if nrzi:  # a 0 changes the level, a 1 keeps it
        level, wire = 1, []
        for b in out:
            level ^= 1 ^ b
            wire.append(level)
        out = wire
    return out


def hdlc_read(levels, nrzi=False):
    """The data of every good frame, from a recording with one level per bit."""
    if nrzi:
        levels = [1 ^ a ^ b for a, b in zip([1, *levels], levels)]
    frames = []
    for part in "".join(map(str, levels)).split("01111110"):
        bits = part.replace("111110", "11111")
        data = [int(bits[i:i + 8][::-1], 2) for i in range(0, len(bits) - 7, 8)]
        if len(bits) % 8 == 0 and len(data) > 2 and hdlc_check(data[:-2]) == data[-2] | data[-1] << 8:
            frames.append(data[:-2])
    return frames


def shaky(levels, scale=1.0, jitter=0.0, rng=random):
    """What a recorder sees when every edge is a little off."""
    out, t, at = [], 0.0, 0
    for v, n in runs(levels):
        t += n * scale
        end = round(t + rng.uniform(-jitter, jitter))
        out += [v] * (end - at)
        at = end
    return out


if __name__ == "__main__":
    rng = random.Random(0)
    assert hdlc_check(b"123456789") == 0x906E  # the usual check value (CRC-16/X-25)
    assert unpack(pack([1, 0, 1], 0)) == [1, 0, 1, 0, 0, 0, 0, 0]
    # From the remote's side: a 1 is dark, then light. Address 5, command 0x35 is 11 0 00101 110101.
    assert "".join(map(str, rc5(5, 0x35)[4::8])) == "0101" "10" "1010011001" "010110011001"
    assert len(cec([0x4F, 0x36])) == 45 + 20 * 24
    for _ in range(300):
        a, k, t = rng.randrange(32), rng.randrange(64), rng.randrange(2)
        module = [1 ^ v for v in rc5(a, k, t)][8:] + [1] * 40
        assert rc5_read(shaky(module, rng.uniform(.95, 1.05), .6, rng)) == (a, k, t)
        s, n = rng.randrange(16), [rng.randrange(16) for _ in range(6)]
        fine = [v for v in sent(s, n) + [1] * 20 for _ in range(6)]
        assert sent_read(shaky(fine, rng.uniform(.8, 1.2), .3, rng)) == [(s, n)]
        m = [rng.randrange(256) for _ in range(rng.randint(1, 16))]
        assert cec_read(shaky(cec(m), 1, .9, rng)) == (m, False)
        for nrzi in (False, True):
            assert hdlc_read(hdlc(m, nrzi) + [1] * 3, nrzi) == [m]
    print("waves: PASS")
