"""CC1101 radio chip on SPI: the chip is the controller, the testbench the radio.

fabric_config.spi as the repository had it, at 6 MHz in place of 10 (the radio's limit for a
burst is 6.5). The host frames the commands: queue the bytes of one, GO 0; CS stays low until
the FIFO is empty. RX FIFO 0 gets the radio's byte for each byte sent, its status first.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "test"))
import fabric_config  # noqa: E402
from chipmunk import Config  # noqa: E402

fast = Config()
fabric_config.spi(fast)
c = Config()
for kind, args, kwargs in fast.calls:
    getattr(c, kind)(*args, **{**kwargs, "period": 4} if (kind, args) == ("cnt", (0,)) else kwargs)  # 10 clocks a bit

FREE, NONE = 0x0F, 0x00  # the radio's status: idle with 15 bytes free to send; to a read, idle with 0 bytes received
# (bytes sent, the radio's bytes wanted, what sigrok must show)
COMMANDS = [
    ([0x30], [FREE], "Strobe SRES"),
    ([0x0D, 0x10], [FREE] * 2, "Write: FREQ2 (0D) = 10"),
    ([0x44, 0xD3, 0x91, 0x3D], [FREE] * 4, "Burst write: SYNC1 (04) = D3 91 3D"),
    ([0x8D, 0x00], [NONE, 0x10], "Read: FREQ2 (0D) = 10"),
    ([0xC4, 0x00, 0x00, 0x00], [NONE, 0xD3, 0x91, 0x3D], "Burst read: SYNC1 (04) = D3 91 3D"),
    ([0xF1, 0x00], [NONE, 0x14], "Status read: VERSION (31) = 14"),
    ([0x7F, 0x03, 0xAA, 0xBB, 0xCC], [FREE] * 5, "Burst write: FIFO (3F) = 03 AA BB CC"),
    ([0x35], [FREE], "Strobe STX"),
]
FILES = {"script": [n for sent, back, shown in COMMANDS for n in (len(sent), *sent, *back)] + [0]}
RATE = 60_000_000
DECODE = "spi:clk=0:mosi=1:cs=2:miso=3,cc1101"


def status(sent, shown):
    if sent[0] < 0x80:
        return "Status = 0F; STATE is IDLE, 15 bytes free in TX FIFO"
    # sigrok words the count as free bytes after a single read: its slip, the number is right
    return "Status = 00; STATE is IDLE, 0 bytes " + ("free in TX FIFO" if shown.startswith("Read") else "available in RX FIFO")


WANT = [w for sent, back, shown in COMMANDS for w in
        ((shown, status(sent, shown)) if "Strobe" in shown else (status(sent, shown), shown))]
