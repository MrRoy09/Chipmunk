"""FlexRay, 10 Mbit/s: the chip sends two frames of a car's network. The wave player, a cell a bit; the host works out
the bits, both checksums included. It only sends, and when is up to the host: no cycle, no slots."""
import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, 6, rest=1)


def crc(bits, polynomial, size, start):
    r = start
    for b in bits:
        r = r << 1 ^ (polynomial if r >> size - 1 & 1 ^ b else 0)
        r &= (1 << size) - 1
    return [r >> i & 1 for i in range(size - 1, -1, -1)]


def number(value, size):
    return [value >> i & 1 for i in range(size - 1, -1, -1)]


def frame(ident, cycle, data):
    checked = [0, 0] + number(ident, 11) + number(len(data) // 2, 7)  # sync, startup, number, length in words
    bits = [0, 0, 1] + checked + crc(checked, 0x385, 11, 0x1A) + number(cycle, 6) + [b for v in data for b in number(v, 8)]
    bits += crc(bits, 0x5D6DCB, 24, 0xFEDCBA)
    wire = [0] * 8 + [1]  # transmission start, frame start
    for n in range(0, len(bits), 8):
        wire += [1, 0] + bits[n:n + 8]
    return wire + [0, 1] + [1] * 20, bits


FRAMES = [(5, 1, [0xDE, 0xAD, 0xBE, 0xEF]), (100, 63, [0, 0xFF, 0x55, 0xAA, 0x12, 0x34])]
BENCH = "player"
FILES = {"bytes": waves.pack([1] * 16 + [v for f in FRAMES for v in frame(*f)[0]], 1)}
RATE = 60_000_000
DECODE = "flexray:channel=0"
WANT = [w for i, cyc, d in FRAMES for w in ("Transmission start sequence", "FSS", "Null frame indicator: data frame", f"Frame ID: {i}", f"Payload length: {len(d) // 2}", "(OK)", f"Cycle: {cyc}",
                                            *[f"Data byte {n}: 0x{v:02x}" for n, v in enumerate(d)], "Frame CRC: 0x", "(OK)", "Frame end sequence", "Channel idle delimiter")]
