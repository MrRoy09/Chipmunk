"""RS-485 sender, for Modbus RTU and others: data on pin0, driver enable on pin1, lane 0,
115200 baud, 8 data bits, no parity, 2 stop bits, for rs485_tb.sv.

Queue the bytes, then go0. The enable is high exactly from the first start bit to the end
of the last stop bit, so the answer can come at once. Keep the FIFO from running empty
until the last byte: an empty FIFO ends the message. To hear the answer use the UART
receiver of fabric_config.py; if the transceiver listens while it sends, that hears our own
bytes too.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

BIT = 520  # clocks


def modbus(address, function, data):
    """A Modbus RTU message with its checksum."""
    message = [address, function, *data]
    crc = 0xFFFF
    for b in message:
        crc ^= b
        for _ in range(8):
            crc = crc >> 1 ^ (0xA001 if crc & 1 else 0)
    return message + [crc & 0xFF, crc >> 8]


assert modbus(1, 3, [0, 0, 0, 10]) == [1, 3, 0, 0, 0, 10, 0xC5, 0xCD]  # the usual worked example

c = Config()
c.cnt(0, period=BIT - 1, start="go0", en="glue8")
c.cnt(1, period=10, start="go0", en="cnt0")                              # 11 bits
c.glue(8, lambda y, go, done, e: (1 ^ e) if go | done else y, "glue8", "go0", "cnt1", "txempty0")  # busy
c.glue(1, lambda go, done, e: (go | done) & (1 ^ e), "go0", "cnt1", "txempty0")                    # load
c.shr(0, lsb_first=1, start_bit=1, load="glue1", shift="cnt0", din=1)
c.glue(2, lambda y: y, "glue8")                                          # the enable, in step with the data
c.pin(0, out="shr0", oe=1, idle_high=1)
c.pin(1, out="glue2", oe=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
