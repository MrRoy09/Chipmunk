"""Eight codes of host/waves.py on the chip's wires: `make unit-codes`, or python3 test/codes.py [name...]

waves.py checks its codes against its own readers, which would share a misunderstanding. Here the player of
wave_config.py or pair_config.py puts them on real wires, and receivers written from the standards, which use
nothing of waves.py, measure every pulse in microseconds. Each receiver must also refuse the same record with a pulse
missing and with a clock 15% off. What the chip can record (LISTEN in waves.py) is played back to its recorder 1% too fast and too slow.

All at true speed but the slowest: IRIG-B is sent 100 times as fast and EV1527 10 times, and SIRC is recorded 10 times as fast.
"""
import multiprocessing
import pathlib
import random
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent.parent
BUILD = ROOT / "test/sim_build"
sys.path[:0] = [str(ROOT / "host"), str(ROOT / "test")]
import pair_config  # noqa: E402
import wave_config  # noqa: E402
import waves  # noqa: E402
from chipmunk import Config  # noqa: E402

rng = random.Random(1553)


class Refused(Exception):
    pass


def need(ok, what):
    if not ok:
        raise Refused(what)


def near(us, want, off, what):
    need(abs(us - want) <= off, f"{what}: {us:.2f} us and not {want}")


# ---- the receivers. A wire is [(level, us)], a level and how long it lasted.

def bits_to_int(bits):
    """First bit lowest."""
    return sum(b << i for i, b in enumerate(bits))


def sirc(wire):
    """Sony, 12 bits: light in bursts of 40 kHz; 2.4 ms to start, then 1.2 ms for a 1 and 0.6 ms for a 0, with 0.6 ms of dark
    before each; 7 bits of command and 5 of address, lowest first."""
    bursts, dark = [], None  # [(us of light, us of dark after it)]
    for level, us in wire:
        if level:
            near(us, 12.5, .1, "half a period of the carrier")
            if not bursts or dark > 100:
                bursts.append([us, 0])
            else:
                near(dark, 12.5, .1, "half a period of the carrier")
                bursts[-1][0] += dark + us
        else:
            dark = us
            if bursts:
                bursts[-1][1] = us
    out = []
    while bursts:
        frame, bursts = bursts[:13], bursts[13:]
        need(len(frame) == 13, "a frame is cut short")
        near(frame[0][0], 2400, 30, "the start")
        for _, off in frame[:-1]:
            near(off, 600, 30, "the dark")
        need(frame[-1][1] > 5000, "no pause after the frame")
        bits = [int(on > 900) for on, _ in frame[1:]]
        for b, (on, _) in zip(bits, frame[1:]):
            near(on, 1200 if b else 600, 30, "a bit")
        out.append((bits_to_int(bits[7:]), bits_to_int(bits[:7])))
    return out


def ev1527(wire, unit=350):
    """Data sheet: a preamble of 1 unit high and 31 low, then 24 bits, highest first: 3 high and 1 low for a 1, 1 and 3 for a 0."""
    out, i = [], 1 if not wire[0][0] else 0
    pulses = [(wire[k][1], wire[k + 1][1]) for k in range(i, len(wire) - 1, 2)]
    while pulses:
        near(pulses[0][0], unit, 5, "the preamble's pulse")
        need(pulses[0][1] > 30.9 * unit, "the preamble's pause")
        frame, pulses = pulses[1:25], pulses[25:]
        if not frame:
            break  # the preamble that ends the last frame
        need(len(frame) == 24, "a frame is cut short")
        code = 0
        for high, low in frame:
            b = high > low
            near(high, (3 if b else 1) * unit, 5, "high")
            near(low, (1 if b else 3) * unit, 5, "low")
            code = code << 1 | b
        out.append(code)
    return out


def level_at(wire, times):
    out, at, end = [], -1, 0
    for t in times:
        while end <= t:
            at += 1
            need(at < len(wire), "the wire ends too soon")
            end += wire[at][1]
        out.append(wire[at][0])
    return out


def starts(wire):
    """[(when, level that begins)]"""
    t, out = 0, []
    for level, us in wire:
        out.append((t, level))
        t += us
    return out, t


def sbus(wire):
    """Futaba: 100000 baud, 8 bits, even parity, 2 stop bits, all upside down; 25 bytes: 0F, 16 channels of 11 bits,
    lowest first, a byte of flags, 00."""
    edges, end = starts(wire)
    rises, data, t = [t for t, v in edges if v], [], -1
    begun = []
    for r in rises:
        if r < t:
            continue
        w = [1 - v for v in level_at(wire, [r + 10 * i + 5 for i in range(12)])]
        for e, _ in edges:
            if r <= e < r + 115:
                near((e - r + 5) % 10 - 5, 0, .3, "an edge away from the clock")
        need(w[0] == 0 and w[10] == w[11] == 1, "no start or stop bit")
        need(sum(w[1:10]) % 2 == 0, "parity")
        data.append(bits_to_int(w[1:9]))
        begun.append(r)
        t = r + 115
    need(len(data) % 25 == 0, f"{len(data)} bytes")
    out = []
    for n in range(0, len(data), 25):
        f = data[n:n + 25]
        need(f[0] == 0x0F and f[24] == 0, "header or footer")
        need(begun[n + 24] - begun[n] < 24 * 120 + 5, "a gap inside the frame")
        stream = [b >> i & 1 for b in f[1:23] for i in range(8)]
        out.append(([bits_to_int(stream[11 * c:11 * c + 11]) for c in range(16)], f[23]))
    return out


def vpw(wire):
    """SAE J1850, 10.4 kbit/s: 200 us high to start; then every level is a bit: a 1 is 128 us low or 64 us high, a 0 is 64 us low or
    128 us high; highest bit first, a CRC at the end (x^8+x^4+x^3+x^2+1, starts at FF, inverted), 280 us low."""
    out, bits = [], None
    for level, us in wire:
        if bits is None:
            if level:
                near(us, 200, 5, "the start")
                bits = []
        elif us > 240:
            need(not level and us >= 280, "the end")
            need(len(bits) % 8 == 0 and bits, "not whole bytes")
            data = bytes(int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))
            reg = int.from_bytes(data[:-1], "big") ^ 0xFF << 8 * (len(data) - 2)  # long division
            reg <<= 8
            for k in range(8 * len(data) - 1, 7, -1):
                if reg >> k & 1:
                    reg ^= 0x11D << k - 8
            need(reg ^ 0xFF == data[-1], "the checksum")
            out.append(list(data))
            bits = None
        else:
            long = us > 96
            near(us, 128 if long else 64, 3, "a bit")
            bits.append(int(long != bool(level)))
    need(bits is None, "a message is cut short")
    return out


def irig(wire):
    """IRIG standard 200, B002: every 10 ms a pulse, 2 ms for a 0, 5 ms for a 1, 8 ms for a mark; marks at 0, 9, 19 ... 99.
    BCD, lowest bit first: seconds from 1, minutes from 10, hours from 20, days from 30."""
    edges, _ = starts(wire)
    rises = [t for t, v in edges if v]
    for a, b in zip(rises, rises[1:]):
        near(b - a, 10000, 20, "from pulse to pulse")
    kinds = []
    for us in [us for v, us in wire if v]:
        k = min((2000, "0"), (5000, "1"), (8000, "M"), key=lambda k: abs(k[0] - us))
        near(us, k[0], 20, "a pulse")
        kinds.append(k[1])
    out = []
    need(len(kinds) % 100 == 0, "not whole seconds")
    for n in range(0, len(kinds), 100):
        f = kinds[n:n + 100]
        need([i for i in range(100) if f[i] == "M"] == [0, 9, 19, 29, 39, 49, 59, 69, 79, 89, 99], "the marks")

        def bcd(*weights):
            return sum(w for i, w in weights if f[i] == "1")
        ones, tens = (1, 2, 4, 8), (10, 20, 40, 80)
        sec = bcd(*zip(range(1, 5), ones), *zip(range(6, 9), tens))
        minute = bcd(*zip(range(10, 14), ones), *zip(range(15, 18), tens))
        hour = bcd(*zip(range(20, 24), ones), *zip(range(25, 27), tens))
        day = bcd(*zip(range(30, 34), ones), *zip(range(35, 39), tens), (40, 100), (41, 200))
        out.append((day, hour, minute, sec))
    return out


def arinc429(wire):
    """Mark 33 DITS at 100 kbit/s. Levels are LO * 2 + HI: 5 us of HI for a 1 or of LO for a 0, then 5 us of neither. 32 bits: the label, its
    highest digit first; then, lowest bit first, 2 of SDI, 19 of data, 2 of SSM; odd parity. At least 4 bits of quiet between words."""
    out, bits = [], []
    quiet = 1e9
    for v, us in wire:
        need(v != 3, "both wires high")
        if v:
            near(us, 5, .05, "a pulse")
            if bits and quiet > 6:
                need(quiet >= 40 and len(bits) == 32, f"a pause after {len(bits)} bits")
                out.append(bits)
                bits = []
            bits.append(v & 1)
        else:
            quiet = us
    need(quiet >= 40 and len(bits) == 32, f"the last word has {len(bits)} bits")
    words = []
    for b in [*out, bits]:
        need(sum(b) % 2 == 1, "parity")
        label = b[0] * 200 + b[1] * 100 + b[2] * 40 + b[3] * 20 + b[4] * 10 + b[5] * 4 + b[6] * 2 + b[7]  # reads as octal
        words.append((label, bits_to_int(b[10:29]), bits_to_int(b[8:10]), bits_to_int(b[29:31])))
    return words


def mil1553(wire):
    """MIL-STD-1553B: 1 Mbit/s, Manchester: a 1 is high then low. 20 us a word: 1.5 us high and 1.5 low before a command or
    status, the other way round before data; 16 bits, highest first; odd parity. Levels are inverted * 2 + true.
    The standard lets an edge be 25 ns off. [[(is a command, value)]], a list for each message."""
    edges, _ = starts(wire)
    out, busy, begin = [], False, 0
    spans = []
    for t, v in edges:
        need(v != 3, "both wires high")
        if v and not busy:
            busy, begin = True, t
        if not v and busy:
            busy = False
            spans.append((begin, t))
    need(not busy, "no end")
    for begin, end in spans:
        n = round((end - begin) / 20)
        near(end - begin, 20 * n, .025, "whole words")
        for t, _ in edges:
            if begin <= t <= end:
                near((t - begin + .25) % .5 - .25, 0, .025, "an edge")
        message = []
        for k in range(n):
            half = [v == 1 for v in level_at(wire, [begin + 20 * k + .5 * i + .25 for i in range(40)])]
            need(half[:6] in ([1, 1, 1, 0, 0, 0], [0, 0, 0, 1, 1, 1]), "the sync")
            need(all(half[i] != half[i + 1] for i in range(6, 40, 2)), "a bit without an edge in its middle")
            bits = half[6::2]
            need(sum(bits) % 2 == 1, "parity")
            message.append((bool(half[0]), int("".join(str(int(b)) for b in bits[:16]), 2)))
        out.append(message)
    return out


# ---- what is sent: name -> (settings, levels of pin0, of pin1 or None, receiver, what it must hear, scale)

def single(cell, rest=0, **mode):
    c = Config()
    wave_config.player(c, cell, rest=rest, **mode)
    return c


def join(parts, pause, rest=0):
    return [v for p in parts for v in [*p, *[rest] * pause]]


def pairs(parts, pause, rest=0):
    return [join([p[i] for p in parts], pause, rest) for i in (0, 1)]


KEYS = [(1, 18), (1, 21), (0b10110, 0b0101101)]  # volume up and power of a Sony television; and one that is no palindrome
CODES = [0xA5C3E1, 0x000002]
FRAMES = [([rng.randrange(2048) for _ in range(16)], 0b0101), ([172, 992, 1811, 2047, 0, 1, 1024] + [992] * 9, 0)]
# A car's answer to "which data do you have", as printed in the data sheet of the ELM327: its checksum is FA.
CAR = [bytes.fromhex("486B104100BE3EB811FA"), bytes.fromhex("686AF10100")]
TIMES = [(365, 23, 59, 59), (1, 0, 0, 0), (278, 17, 46, 38)]
WORDS = [(0o203, 0x2A5F3, 1, 3), (0o310, 0x00001, 2, 0), (0o377, 0x40000, 0, 1), (0o001, 0, 0, 0)]
BUS = [[(True, 0x0823), (False, 0xBEEF), (False, 0x0001), (False, 0x8000)], [(True, 0x0800)], [(False, 0xFFFF), (False, 0)]]
SHOW = [[[0x40], [0xC0, 0x3F, 0x06, 0x5B, 0x4F], [0x8F]]]  # 0123, as bright as it goes

CASES = {
    "sirc": (single(waves.SIRC_CELL, carrier=750), join([waves.sirc(*k) for k in KEYS], 9), None, sirc, KEYS, 1),
    "ev1527": (single(waves.EV1527_CELL // 10), join([waves.ev1527(c) for c in CODES], 0) + waves.ev1527(0)[:32], None, ev1527, CODES, 10),
    "sbus": (single(waves.SBUS_CELL), join([waves.sbus(*f) for f in FRAMES], 100), None, sbus, FRAMES, 1),
    "vpw": (single(waves.VPW_CELL), join([waves.vpw(m[:-1] if i == 0 else m) for i, m in enumerate(CAR)], 3), None, vpw,
            [list(CAR[0]), [*CAR[1], None]], 1),
    "irig": (single(waves.IRIG_CELL // 100), join([waves.irig(*t) for t in TIMES], 0), None, irig, TIMES, 100),
    "tm1637": (pair_config.pair(waves.TM1637_CELL, rest=1, open_drain=1),
               *pairs([waves.tm1637(*s) for s in SHOW], 8, 1), None, SHOW[0], 1),
    "arinc429": (pair_config.pair(waves.ARINC_CELL), *pairs([waves.arinc429(*w) for w in WORDS], 0), arinc429,
                 [(int(f"{w[0]:o}"), *w[1:]) for w in WORDS], 1),
    "mil1553": (pair_config.pair(waves.MIL1553_CELL), *pairs([waves.mil1553(*m) for m in BUS], 16), mil1553, BUS, 1),
}
READ = {"sirc": lambda r: waves.sirc_read(r), "ev1527": lambda r: waves.ev1527_read(r), "sbus": lambda r: waves.sbus_read(r),
        "vpw": lambda r: waves.vpw_read(r), "irig": lambda r: waves.irig_read(r)}


def simulate(name, tag, c, files, *flags):
    paths = []
    for key, numbers in {"cfg": [a << 8 | b for a, b in c.writes()], **files}.items():
        path = BUILD / f"codes_{name}_{tag}.{key}"
        path.write_text("".join(f"{n:x}\n" for n in numbers))
        paths.append(f"+{key}={path}")
    p = subprocess.run(["vvp", "-n", BUILD / "codes_tb", *paths, *flags], capture_output=True, text=True)
    if p.returncode or "end\n" not in p.stdout:
        raise Refused(f"{tag}: {(p.stdout + p.stderr).strip()[-300:]}")
    return p.stdout.split("\n")


def wire_of(record, both, scale=1):
    """The record as [(levels, us)], without instants of no length."""
    rows = [line.split() for line in record.read_text().split("\n") if line]
    rows = [(float(t) * scale / 1000, int(v, 2) & (3 if both else 1)) for t, v in rows]
    wire = []
    for (t, v), (after, _) in zip(rows, rows[1:]):
        if after - t < 1e-4:
            continue
        if wire and wire[-1][0] == v:
            wire[-1] = (v, wire[-1][1] + after - t)
        else:
            wire.append((v, after - t))
    return wire


def refuses(receiver, wire, want):
    try:
        return not same(receiver(wire), want)
    except Refused:
        return True


def same(got, want):
    if len(got) != len(want):
        return False
    return all(a == b or isinstance(b, list) and None in b and a[:-1] == b[:-1] for a, b in zip(got, want))  # None: any


def run(name):
    c, zero, one, receiver, want, scale = CASES[name]
    try:
        rest = 1 if name == "tm1637" else 0
        files = {"zero": waves.pack(zero, rest)} | ({"one": waves.pack(one, rest)} if one else {})
        record = BUILD / f"codes_{name}.log"
        cell_us = c_cell(name) / 60
        out = simulate(name, "play", c, files, f"+rec={record}", f"+tail={int(20 * cell_us) + 1}", "+display" if name == "tm1637" else "+low")
        if name == "tm1637":
            heard, now = [], None
            for line in out:
                if line == "start":
                    now = []
                elif line.startswith("byte"):
                    now.append(int(line[5:], 16))
                elif line == "stop":
                    heard.append(now)
            need(heard == want, f"the display got {heard}")
            return f"{name}: PASS ({sum(map(len, want))} bytes to a display, each acknowledged)"
        wire = wire_of(record, bool(one), scale)
        if one:  # as the pins switch on, before the first message, both show a 1 for a clock (pair_config.py)
            need(wire[0][0] == 0 and wire[1][0] == 3 and wire[1][1] < .02, "the pins do not switch on as they should")
            wire = wire[2:] if wire[2][0] else [(0, wire[0][1] + wire[2][1]), *wire[3:]]
        got = receiver(wire)
        need(same(got, want), f"heard {got}")
        middle = len(wire) // 2
        middle -= wire[middle][0] == 0
        missing = [*wire[:middle - 1], (0, sum(us for _, us in wire[middle - 1:middle + 2])), *wire[middle + 2:]]
        need(refuses(receiver, missing, want), "the receiver does not notice a missing pulse")
        need(refuses(receiver, [(v, us * 1.15) for v, us in wire], want), "the receiver does not notice a wrong clock")
        note = ""
        if name in READ:
            note = ", and recorded 1% fast and slow"
            replay = record
            if name == "sirc":  # a receiver module: low while there is light, 40 us late to see its end
                replay, t, lines, light = BUILD / "codes_sirc_module.log", 0, ["0 01"], False
                for v, us in wire:
                    if v and not light:
                        lines.append(f"{t * 1000:.3f} 00")
                        light = True
                    elif not v and us > 100 and light:
                        lines.append(f"{(t + 40) * 1000:.3f} 01")
                        light = False
                    t += us
                replay.write_text("\n".join([*lines, f"{t * 1000:.3f} 01"]) + "\n")
            cell, quiet = waves.LISTEN[name]
            faster = 10 if name == "sirc" else 1  # than the record
            for speed in (.99, 1.01):
                c = Config()
                wave_config.recorder(c, cell // scale // faster, quiet)
                us = cell // scale // faster / 60
                out = simulate(name, f"hear{speed}", c, {}, f"+replay={replay}", f"+speed={speed * faster}", f"+tail={int((quiet + 20) * us) + 1}")
                recordings, last = [], -1e18
                for t, b in [line.split()[1:] for line in out if line.startswith("got")]:
                    if float(t) - last > 9 * us * 1000:
                        recordings.append([])
                    recordings[-1].append(int(b, 16))
                    last = float(t)
                read = [READ[name](waves.unpack(r)) for r in recordings]
                read = [x for r in read for x in r] if name in ("ev1527", "irig") else read
                sent = [list(CAR[0][:-1]), list(CAR[1])] if name == "vpw" else want
                need(read == sent, f"recorded at {speed}: {read}")
        return f"{name}: PASS ({len(want)} messages{note})"
    except (Refused, ValueError, IndexError) as e:
        return f"{name}: FAIL {type(e).__name__} {e}"


def c_cell(name):
    return {"sirc": waves.SIRC_CELL, "ev1527": waves.EV1527_CELL // 10, "sbus": waves.SBUS_CELL, "vpw": waves.VPW_CELL, "irig": waves.IRIG_CELL // 100,
            "tm1637": waves.TM1637_CELL, "arinc429": waves.ARINC_CELL, "mil1553": waves.MIL1553_CELL}[name]


if __name__ == "__main__":
    BUILD.mkdir(exist_ok=True)
    chip = [ROOT / "src" / f"{f}.sv" for f in "cnt shr pin glue fifo fsm_ram crc block fabric".split()]
    ram = [ROOT / "test/ihp_sram" / f for f in ("RM_IHPSG13_1P_64x16_c2.v", "RM_IHPSG13_1P_core_behavioral.v")]
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-I", ROOT / "test", "-s", "codes_tb", "-o", BUILD / "codes_tb",
                    *chip, *ram, ROOT / "test/codes_tb.sv"], check=True)
    single(waves.IRIG_CELL), single(waves.EV1527_CELL)  # their true speeds fit the counters as well
    with multiprocessing.Pool() as pool:
        lines = [print(line, flush=True) or line for line in pool.imap_unordered(run, sys.argv[1:] or CASES, chunksize=1)]
    sys.exit(any("FAIL" in line for line in lines))
