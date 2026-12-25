"""SWD: the chip is the debugger, the testbench an ARM debug port.

test/swd_config.py and its connect(), request(), read_part() and write_part() as the
repository had them.
"""
import swd_config
from swd_config import connect, read_part, request, write_part

c = swd_config.c
IDCODE = 0x2BA01477
# (address, value, is it a read, what sigrok calls the register)
TRANSFERS = [(0, IDCODE, 1, "IDCODE"), (4, 0x50000000, 0, "W CTRL/STAT"), (4, 0x50000000, 1, "R CTRL/STAT"),
             (8, 0xF0, 0, "W SELECT"), (0xC, 0, 1, "RDBUFF")]


def part(pair, check=0, want=0):
    """For the testbench: count, what to check, data bytes, drive bytes, the value wanted."""
    data, drive = pair
    return [len(data), check, *data, *drive] + ([want >> 8 * i & 255 for i in range(4)] if check == 2 else [])


data, drive = connect()
script = [n for i in range(0, len(data), 8) for n in part((data[i:i + 8], drive[i:i + 8]))]
for address, value, read, name in TRANSFERS:
    script += part(request(address, read), 1)
    script += part(read_part(), 2, value) if read else part(write_part(value))
FILES = {"script": script + [0]}
RATE = 60_000_000
DECODE = "swd:swclk=0:swdio=1"
WANT = ["LINERESET", "JTAG->SWD", "LINERESET"] + [w for address, value, read, name in TRANSFERS for w in (name, "OK", f"0x{value:08x}")]
