"""UART to SPI adapter, both ways, for bridge_tb.sv and test.py. No host once it is set up.

  UART in in0 -> SHR 1 -> RX FIFO 1 -link-> TX FIFO 0 -> SHR 0 -> SPI (SCK p0, MOSI p1, MISO in1, CS p2)
  UART out p3 <- SHR 3 <- TX FIFO 3 <-link- RX FIFO 0 <- the SPI reply

UART is 115200 baud 8N1, SPI is mode 0 at 10 MHz. SPI is far quicker, so every byte
is a transfer of its own and nothing piles up.

Both senders start themselves: a GLUE pulses when a byte waits and the sender is free.
It must look at its own output too, because busy only shows one clock later.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402


def begin(empty, busy, begun):
    return (1 ^ empty) & (1 ^ busy) & (1 ^ begun)


def uart_receive(c):
    """Lane 1, in0. GLUE 9 remembers busy."""
    c.glue(5, lambda fall, busy: fall & (1 ^ busy), "in0.fall", "glue9")                             # start
    c.glue(9, lambda start, b, done: start | b & (1 ^ done), "glue5", "glue9", "cnt3")             # busy
    c.glue(7, lambda done: done, "cnt3")                                                           # save
    c.cnt(2, period=519, start_value=260, start="glue5", en="glue9")
    c.cnt(3, period=8, start="glue5", en="cnt2")
    c.shr(1, lsb_first=1, shift="cnt2", din="in0.level", push="glue7")


def spi(c, link, own_cs=True):
    """SPI controller, lane 0: sends whatever RX FIFO link gets. own_cs: every byte is a transfer."""
    c.glue(6, begin, "txempty0", "glue10", "glue6")                                                 # begin
    c.cnt(0, period=2, start="glue6", en="glue10")
    c.cnt(1, period=7, start="glue6", en="glue1")
    c.glue(0, lambda tick, sck: sck ^ tick, "cnt0", "glue0")                                       # SCK
    c.glue(1, lambda tick, sck: tick & sck, "cnt0", "glue0")                                       # shift
    c.glue(10, lambda b, go, done, e: (b | go) & (1 ^ (done & e)), "glue10", "glue6", "cnt1", "txempty0")  # busy
    c.glue(3, lambda go, done, e: go | done & (1 ^ e), "glue6", "cnt1", "txempty0")                # load
    c.glue(4, lambda done: done, "cnt1")                                                           # save
    c.shr(0, load="glue3", shift="glue1", din="in1.level", push="glue4", link=link)
    c.pin(0, out="glue0", oe=1)
    c.pin(1, out="shr0", oe=1)
    if own_cs:
        c.glue(8, lambda b, go, done, e: 1 ^ (b | go) & (1 ^ (done & e)), "glue10", "glue6", "cnt1", "txempty0")  # CS
        c.pin(2, out="glue8", oe=1, idle_high=1)


def uart_send(c, link, bit=520):
    """Lane 3, pin3: sends whatever RX FIFO link gets. Ten bits: start, 8 data, stop."""
    c.glue(12, begin, "txempty3", "glue13", "glue12")                                                 # begin
    c.glue(13, lambda go, b, done: go | b & (1 ^ done), "glue12", "glue13", "cnt9")                   # busy
    c.cnt(8, period=bit - 1, start="glue12", en=1)
    c.cnt(9, period=9, start="glue12", en="cnt8")
    c.shr(3, lsb_first=1, start_bit=1, load="glue12", shift="cnt8", din=1, link=link)
    c.pin(3, out="shr3", oe=1, idle_high=1)


c = Config()
uart_receive(c)
spi(c, link=1)
uart_send(c, link=0)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
