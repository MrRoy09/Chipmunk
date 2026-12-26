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


# ---- Sony SIRC infrared remotes, 12 bits. Player with carrier=750 (40 kHz), rest 0.

SIRC_CELL = 36000  # 600 us


def sirc(address, command):
    if not (0 <= address < 32 and 0 <= command < 128):
        raise ValueError("5 bits of address and 7 of command")
    out = [1] * 4
    for i in range(12):
        out += [0] + [1] * (1 + ((address << 7 | command) >> i & 1))
    return out


def sirc_read(levels, cell=8):
    """(address, command) from the recording of a receiver module, with this many cells per 600 us."""
    r = [(v, round(n / cell)) for v, n in runs(levels)]
    if r[0] != (0, 4) or len(r) < 25 or any(r[i] != (1, 1) for i in range(1, 25, 2) if i < 24):
        raise ValueError("not SIRC")
    v = sum((r[2 + 2 * i][1] - 1) << i for i in range(12))
    return v >> 7, v & 127


# ---- RC-6 infrared remotes, mode 0. Player with carrier=833 (36 kHz), rest 0.

RC6_CELL = 26667  # 444 us


def rc6(address, command, toggle=0):
    if not (0 <= address < 256 and 0 <= command < 256):
        raise ValueError("8 bits each")
    out = [1] * 6 + [0] * 2
    for i, b in enumerate(f"1000{toggle}{address:08b}{command:08b}"):
        out += [int(b)] * (1 + (i == 4)) + [1 - int(b)] * (1 + (i == 4))
    return out


def rc6_read(levels, cell=8):
    """(address, command, toggle) from a receiver module, with this many cells per 444 us."""
    light = [1 ^ v for v, n in runs(levels) for _ in range(min(round(n / cell), 8))] + [0]
    bits, at = [], 8
    if light[:8] != [1] * 6 + [0] * 2 or len(light) < 52:
        raise ValueError("not RC-6")
    for i in range(21):
        w = 1 + (i == 4)
        half = light[at:at + 2 * w]
        if half != [half[0]] * w + [1 - half[0]] * w:
            raise ValueError("not RC-6")
        bits.append(half[0])
        at += 2 * w
    if bits[:4] != [1, 0, 0, 0]:
        raise ValueError("not RC-6 mode 0")
    return number(bits[5:13]), number(bits[13:]), bits[4]


# ---- Cheap 433 MHz remotes and sockets (EV1527), through a radio module. Rests at 0.

EV1527_CELL = 21000  # 350 us, but every remote has its own


def ev1527(code):
    if not 0 <= code < 1 << 24:
        raise ValueError("24 bits: 20 of the remote, 4 of the button")
    return [1] + [0] * 31 + [v for b in f"{code:024b}" for v in ([1, 1, 1, 0] if b == "1" else [1, 0, 0, 0])]


def ev1527_read(levels):
    """All codes in a recording. Remotes repeat them; a real one comes at least twice."""
    r, codes = runs(levels), []
    for i in range(len(r) - 49):
        if r[i][0] and r[i + 1][1] > 20 * r[i][1]:
            pairs = [(r[i + 2 + 2 * k][1], r[i + 3 + 2 * k][1] if i + 3 + 2 * k < len(r) else 0) for k in range(24)]
            if len(pairs) == 24:
                codes.append(number([int(a > b) if k < 23 else int(a > 2 * r[i][1]) for k, (a, b) in enumerate(pairs)]))
    return codes


# ---- S.BUS, radio control receivers and flight controllers. Rests at 0.

SBUS_CELL = 600  # 10 us


def sbus(channels, flags=0):
    if len(channels) != 16 or any(not 0 <= c < 2048 for c in channels):
        raise ValueError("16 channels of 11 bits")
    v = sum(c << 11 * i for i, c in enumerate(channels))
    out = []
    for byte in (0x0F, *v.to_bytes(22, "little"), flags, 0):  # upside-down UART: even parity, 2 stop bits
        bits = [byte >> i & 1 for i in range(8)]
        out += [1] + [1 ^ b for b in bits] + [1 ^ sum(bits) & 1] + [0, 0]
    return out


def sbus_read(levels, cell=6):
    """(channels, flags) from a recording with this many cells per bit."""
    data, at = [], 0
    while len(data) < 25:
        while at < len(levels) and not levels[at]:
            at += 1
        word = [1 ^ v for v in levels[at + cell // 2:at + 12 * cell:cell]]
        if len(word) < 11 or word[0] or sum(word[1:10]) & 1 or not word[10]:
            raise ValueError("damaged")
        data.append(sum(b << i for i, b in enumerate(word[1:9])))
        at += round(10.5 * cell)
    if data[0] != 0x0F:
        raise ValueError("not the start of a frame")
    v = int.from_bytes(bytes(data[1:23]), "little")
    return [v >> 11 * i & 2047 for i in range(16)], data[23]


# ---- J1850 VPW, cars of General Motors and others. Rests at 0 (passive).

VPW_CELL = 480  # 8 us


def j1850_check(data):
    crc = 0xFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = crc << 1 & 255 ^ (0x1D if crc >> 7 else 0)
    return crc ^ 0xFF


def vpw(data):
    if not 1 <= len(data) <= 11:
        raise ValueError("1 to 11 bytes and the checksum")
    out, level = [1] * 25, 0
    for byte in (*data, j1850_check(data)):
        for i in range(7, -1, -1):
            out += [level] * (8 if (byte >> i & 1) == level else 16)
            level ^= 1
    return out + [0] * 35


def vpw_read(levels):
    r = runs(levels)
    if not (r[0][0] and 20 < r[0][1] < 31):
        raise ValueError("not the start of a message")
    bits = [v if n <= 12 else 1 - v for v, n in r[1:] if n < 21]
    data = [number(bits[i:i + 8]) for i in range(0, len(bits) - 7, 8)]
    if len(bits) % 8 or len(data) < 2 or j1850_check(data[:-1]) != data[-1]:
        raise ValueError("damaged")
    return data[:-1]


# ---- IRIG-B time code (B002: 100 pulses a second, plain levels). Rests at 0.

IRIG_CELL = 60000  # 1 ms


def irig(day, hour, minute, second):
    """The second that starts now. Send one after the other without a gap."""
    f = [0] * 100
    for at, width, v in ((1, 4, second % 10), (6, 3, second // 10), (10, 4, minute % 10), (15, 3, minute // 10),
                         (20, 4, hour % 10), (25, 2, hour // 10), (30, 4, day % 10), (35, 4, day // 10 % 10),
                         (40, 2, day // 100)):
        for i in range(width):
            f[at + i] = v >> i & 1
    out = []
    for i, b in enumerate(f):
        high = 8 if i == 0 or i % 10 == 9 else 5 if b else 2
        out += [1] * high + [0] * (10 - high)
    return out


def irig_read(levels):
    """(day, hour, minute, second) of every whole second in a recording."""
    r, times = [n for v, n in runs(levels) if v], []
    w = ["P" if n > 6 else "1" if n > 3 else "0" for n in r]
    for i in range(len(w) - 99):
        f = w[i:i + 100]
        if (i == 0 or w[i - 1] == "P") and [k for k in range(100) if f[k] == "P"] == [0, *range(9, 100, 10)]:
            def v(at, width):
                return int("".join(f[at:at + width])[::-1], 2)
            times.append((v(30, 4) + 10 * v(35, 4) + 100 * v(40, 2), v(20, 4) + 10 * v(25, 2),
                          v(10, 4) + 10 * v(15, 3), v(1, 4) + 10 * v(6, 3)))
    return times


# ---- Qi wireless power, the messages of the receiver (a phone). Needs the coil and its electronics.

QI_CELL = 15000  # 250 us, half a bit


def qi_length(header):
    return (1 if header < 0x20 else 2 + (header - 0x20) // 16 if header < 0x80
            else 8 + (header - 0x80) // 8 if header < 0xE0 else 20 + (header - 0xE0) // 4)


def qi(header, message):
    if len(message) != qi_length(header):
        raise ValueError(f"header {header:#x} goes with {qi_length(header)} bytes")
    check = header
    for b in message:
        check ^= b
    bits = [1] * 14
    for byte in (header, *message, check):
        b = [byte >> i & 1 for i in range(8)]
        bits += [0, *b, 1 ^ sum(b) & 1, 1]
    out, level = [], 0
    for b in bits:  # the level changes at the start of every bit, and in the middle of a 1
        level ^= 1
        out.append(level)
        level ^= b
        out.append(level)
    return out


def qi_read(levels, cell=8):
    """(header, message) from a recording with this many cells per half bit."""
    halves = [min(round(n / cell), 2) for _, n in runs(levels)]
    bits, i = [], 0
    while i < len(halves):
        if halves[i] == 2:
            bits.append(0)
            i += 1
        else:
            bits.append(1)
            i += 2
    if 0 not in bits or bits.index(0) < 4:
        raise ValueError("no preamble")
    bits, data = bits[bits.index(0):], []
    while not data or len(data) < 2 + qi_length(data[0]):
        w, bits = bits[:11], bits[11:]
        if len(w) < 10 or w[0] or not sum(w[1:10]) & 1:
            raise ValueError("damaged")
        data.append(sum(b << k for k, b in enumerate(w[1:9])))
    check = 0
    for b in data:
        check ^= b
    if check:
        raise ValueError("damaged")
    return data[0], data[1:-1]


# ---- EM4100 RFID tags at 125 kHz, what a reader's analog part gives. Any resting level.

EM4100_CELL = 15360  # 256 us, half a bit


def em4100(tag):
    """One round of a tag's 40 bits; tags repeat it for as long as they have power."""
    rows = [[tag >> 36 - 4 * i >> k & 1 for k in (3, 2, 1, 0)] for i in range(10)]
    bits = [1] * 9 + [b for r in rows for b in (*r, sum(r) & 1)] + [sum(c) & 1 for c in zip(*rows)] + [0]
    return [v for b in bits for v in (b, 1 - b)]


def em4100_read(levels, cell=8):
    """The tag's number, or ValueError. Needs two rounds, as a recording starts anywhere."""
    half = [v for v, n in runs(levels) for _ in range(min(round(n / cell), 2))]
    for start in (0, 1):
        bits = [a if a != b else None for a, b in zip(half[start::2], half[start + 1::2])]
        for flip in (0, 1):  # readers differ in which way round it is
            for i in range(len(bits) - 63):
                b = bits[i:i + 64]
                if None in b:
                    continue
                b = [x ^ flip for x in b]
                rows = [b[9 + 5 * k:14 + 5 * k] for k in range(11)]
                if (all(b[:9]) and not b[63] and not any(sum(r) & 1 for r in rows[:10])
                        and not any(sum(c) & 1 for c in list(zip(*rows))[:4])):
                    return number([x for r in rows[:10] for x in r[:4]])
    raise ValueError("no tag")


# ---- For the two-wire player, test/pair_config.py: (levels of pin0, levels of pin1)

TM1637_CELL = 150  # 2.5 us, a quarter of a clock; pair(cell, rest=1, open_drain=1), CLK and DIO


def tm1637(*commands):
    """Each command is a list of bytes, such as [0x40], [0xC0, digits...], [0x88 | brightness]."""
    clk, dio = [], []
    for command in commands:
        clk += [1, 1, 1, 0]
        dio += [1, 1, 0, 0]
        for byte in command:
            for b in [byte >> i & 1 for i in range(8)] + [1]:  # the display pulls the 9th low
                clk += [0, 1, 1, 0]
                dio += [b] * 4
        clk += [0, 1, 1, 1]
        dio += [0, 0, 1, 1]
    return clk, dio


def tm1637_read(clk, dio):
    """What a display makes of it."""
    commands, bits = [], None
    for (c0, d0), (c1, d1) in itertools.pairwise(zip(clk, dio)):
        if c0 and c1 and d0 != d1:
            if d1 == 0:
                bits = []
            else:
                commands.append([sum(b << i for i, b in enumerate(bits[n:n + 8])) for n in range(0, len(bits) - 1, 9)])  # the stop clocks once more
        elif c1 and not c0 and bits is not None:
            bits.append(d1)
    return commands


ARINC_CELL = 300  # 5 us, half a bit at 100 kbit/s. To a line driver such as the HI-8586: HI and LO


def arinc429(label, data, sdi=0, ssm=0):
    """label as printed, in octal (0o203); data has 19 bits. Four quiet bits follow."""
    if not (0 <= label < 256 and 0 <= data < 1 << 19):
        raise ValueError("8 bits of label and 19 of data")
    bits = [label >> i & 1 for i in range(7, -1, -1)]  # the label goes highest bit first, the rest lowest
    bits += [(sdi | data << 2 | ssm << 21) >> i & 1 for i in range(23)]
    bits.append(1 ^ sum(bits) & 1)
    return [v for b in bits for v in (b, 0)] + [0] * 8, [v for b in bits for v in (1 - b, 0)] + [0] * 8


def arinc429_read(hi, lo):
    bits = [h for h, l in zip(hi, lo) if h != l]
    if len(bits) != 32 or not sum(bits) & 1:
        raise ValueError("damaged")
    rest = sum(b << i for i, b in enumerate(bits[8:31]))
    return number(bits[:8]), rest >> 2 & 0x7FFFF, rest & 3, rest >> 21


MIL1553_CELL = 30  # half a bit at 1 Mbit/s. To a transceiver: TX and TX inverted, both 0 at rest


def mil1553(*words):
    """(True, value) for a command or status word, (False, value) for data. 5 bytes to a word."""
    out = []
    for command, v in words:
        out += [1, 1, 1, 0, 0, 0] if command else [0, 0, 0, 1, 1, 1]
        for i in range(15, -1, -1):
            out += [v >> i & 1, 1 ^ v >> i & 1]
        parity = 1 ^ v.bit_count() & 1
        out += [parity, 1 - parity]
    return out, [1 - v for v in out]


def mil1553_read(tx, inverted):
    words = []
    for n in range(0, len(tx), 40):
        w = tx[n:n + 40]
        bits = w[6::2]
        if any(a == b for a, b in zip(tx[n:n + 40], inverted[n:n + 40])) or bits != [1 - b for b in w[7::2]] \
                or not sum(bits) & 1 or w[:3] != [w[0]] * 3 or w[3:6] != [1 - w[0]] * 3:
            raise ValueError("damaged")
        words.append((bool(w[0]), number(bits[:16])))
    return words


# For recorder(c, cell, quiet): code -> (cell in clocks, quiet). quiet has to outlast every pause.
LISTEN = {"rc5": (RC5_CELL, 32), "sent": (SENT_LISTEN, 400), "cec": (CEC_CELL, 50), "sirc": (SIRC_CELL // 8, 64),
          "rc6": (RC6_CELL // 8, 64), "ev1527": (EV1527_CELL // 6, 256), "sbus": (SBUS_CELL // 6, 80),
          "vpw": (VPW_CELL, 28), "irig": (IRIG_CELL, 32), "qi": (QI_CELL // 8, 32), "em4100": (EM4100_CELL // 8, 32)}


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
    # ---- the second batch
    assert j1850_check(b"123456789") == 0x4B  # the usual check value (CRC-8/SAE-J1850)
    assert runs(sirc(1, 18))[:6] == [(1, 4), (0, 1), (1, 1), (0, 1), (1, 2), (0, 1)]
    assert [n for _, n in runs(vpw([0x68]))[:5]] == [25, 8, 8, 16, 16]
    # The Qi signal strength packet, and a tag printed 0x0100ABCDEF with its parity bits by hand
    assert qi_length(0x01) == 1 and qi_length(0x51) == 5 and qi_length(0x71) == 7
    assert "".join(map(str, em4100(0x0100ABCDEF)[::2])) == "111111111" "00000" "00011" "00000" "00000" \
        "10100" "10111" "11000" "11011" "11101" "11110" "0000" "0"
    assert arinc429(0o203, 0)[0][:16:2] == [1, 0, 0, 0, 0, 0, 1, 1]
    assert mil1553((True, 0))[0][-2:] == [1, 0]  # odd parity
    for _ in range(300):
        def heard(code, levels, fine, low=.95, high=1.05, jitter=.6, invert=False):
            """The recording, after checking that the recorder would not stop inside it."""
            wave = [v ^ invert for v in levels for _ in range(fine)]
            r = runs(wave)
            longest = max(n for _, n in r[(r[0][0] == invert):-1]) * high + 2 * jitter
            assert longest < LISTEN[code][1], f"{code} needs a quiet time over {longest:.0f}"
            while wave[0] == (1 if invert else 0):
                wave = wave[1:]  # it starts at the first edge
            return shaky(wave + [1 if invert else 0] * 20, rng.uniform(low, high), jitter, rng)
        a, k, t = rng.randrange(32), rng.randrange(128), rng.randrange(2)
        assert sirc_read(heard("sirc", sirc(a, k), 8, invert=True)) == (a, k)
        a, k = rng.randrange(256), rng.randrange(256)
        assert rc6_read(heard("rc6", rc6(a, k, t), 8, invert=True)) == (a, k, t)
        code = rng.randrange(1 << 24)
        assert ev1527_read(heard("ev1527", ev1527(code) * 2 + ev1527(0)[:32], 6, .85, 1.15)) == [code, code]
        ch, fl = [rng.randrange(2048) for _ in range(16)], rng.randrange(16)
        assert sbus_read(heard("sbus", sbus(ch, fl), 6, .99, 1.01, .3)) == (ch, fl)
        m = [rng.randrange(256) for _ in range(rng.randint(1, 11))]
        assert vpw_read(heard("vpw", vpw(m)[:-10], 1, .97, 1.03, .8)) == m
        now = rng.randint(1, 366), rng.randrange(24), rng.randrange(60), rng.randrange(60)
        assert irig_read(heard("irig", irig(*now) + irig(*now)[:20], 1, 1, 1, .4)) == [now]
        h = rng.randrange(256)
        m = [rng.randrange(256) for _ in range(qi_length(h))]
        assert qi_read(heard("qi", qi(h, m), 8, .96, 1.04)) == (h, m)
        tag, off = rng.randrange(1 << 40), rng.randrange(128)
        assert em4100_read(heard("em4100", (em4100(tag) * 3)[off:off + 260], 8)) == tag
        words = [[rng.randrange(256) for _ in range(rng.randint(1, 7))] for _ in range(3)]
        assert tm1637_read(*tm1637(*words)) == words
        w = rng.randrange(256), rng.randrange(1 << 19), rng.randrange(4), rng.randrange(4)
        assert arinc429_read(*arinc429(*w)) == w
        w = [(rng.random() < .5, rng.randrange(65536)) for _ in range(5)]
        assert mil1553_read(*mil1553(*w)) == w and len(mil1553(*w)[0]) == 200
    print("waves: PASS")
