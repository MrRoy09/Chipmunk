"""SPI target, mode 0, lane 0, for spi_target_tb.sv. Someone else drives the clock.
Pins: 0 SCK in, 1 MOSI in, 2 MISO, IN 0 CS.

Queue the reply before the controller pulls CS low; the bytes it sends arrive in
RX FIFO 0. Queue no more than one transfer's reply: the next byte is fetched as
soon as one ends, so an extra one would be lost. No reply queued: MISO is junk.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402


def target(link=None, save=None):
    """save: the formula and signals of a GLUE that decides whether a byte is kept. Without it every
    byte is, in the clock of its last shift."""
    c = Config()
    c.glue(0, lambda fall, cs: fall & (1 ^ cs), "pin0.fall", "in0.level")                 # shift, only when selected
    # MOSI may change on the same edge that shifts, so hold what it was at SCK rising.
    c.glue(1, lambda rise, mosi, held: mosi if rise else held, "pin0.rise", "pin1.level", "glue1")
    c.cnt(1, period=7, start="in0.fall", en="glue0")                                      # 8 bits, fresh for each CS
    c.glue(2, lambda sel, done: sel | done, "in0.fall", "cnt1")                           # load
    if save:
        c.glue(3, *save)
    c.glue(4, lambda cs: 1 ^ cs, "in0.level")                                             # let go of MISO when not selected
    c.shr(0, load="glue2", shift="glue0", din="glue1", push="glue3" if save else "cnt1", link=link)
    c.pin(2, out="shr0", oe="glue4")
    return c


c = target()

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
