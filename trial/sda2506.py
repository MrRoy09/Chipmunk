"""SDA 2506, the memory of old televisions: the chip is the television's processor. It erases a byte, writes it and reads
it back. 62.5 kHz, three wires; the memory answers on the data wire, which the chip hears while it sends 1s."""
import waves
from fit import fit
from lanes import *  # noqa: F403

c = Draft()
serial(c, 480, rest=(0, 1, 1), lanes=3, hear=(1,))
drive(c, {0: 0, 1: 1, 3: 2}, open_drain=(1,))
c = fit(c)
BUSY = 2000  # cells: 16 ms


def low_first(v, bits):
    return [v >> i & 1 for i in range(bits)]


def message(bits, start, low, clocks=0, answer=None):
    """Command bits while CE is high, CE falls with D at `start`, stays low for so many cells."""
    cells = [(0, 1, 1)] * 2 + [(k, b, 1) for b in bits for k in (0, 1)] + [(0, start, 1)] * 2 + [(0, start, 0)] * 2
    first = len(cells)
    cells += [(k, 1, 0) for _ in range(clocks) for k in (1, 0)] + [(0, 1, 0)] * low + [(0, 1, 1)] * 3
    cells += [(0, 1, 1)] * (-len(cells) % 8)
    heard = []
    for n in range(clocks if answer is not None else 0):  # the memory changes D as the clock falls
        cell = first + 2 * n + 1
        heard.append((1, cell if cell % 8 != 7 else cell + 1, answer >> n & 1))
    return [waves.pack([x[w] for x in cells], 1) for w in range(3)], 200, heard


ADDRESS, VALUE = 0x25, 0xA7
BENCH, FLAGS, WIRES = "sda2506", ["+lanes=3", "+low=01"], 16
FILES = script(message(low_first(0, 8) + low_first(ADDRESS, 7) + [1], 1, BUSY),
               message(low_first(VALUE, 8) + low_first(ADDRESS, 7) + [1], 0, BUSY),
               message(low_first(ADDRESS, 7) + [0], 1, 2, 8, VALUE))
RATE = 1_000_000
DECODE = "sda2506:clk=0:d=1:ce=3"
WANT = [f"addr: {ADDRESS:02X}", "CB: 01", f"Erase: {ADDRESS:02X}", f"addr: {ADDRESS:02X}", "CB: 01", f"data: {VALUE:02X}", f"Write to {ADDRESS:02X}: {VALUE:02X}",
        f"addr: {ADDRESS:02X}", "CB: 00", f"read: {ADDRESS:02X}", "sda2506-1: read\n", f"sda2506-1: {VALUE:02X}\n"]
