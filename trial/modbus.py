"""Modbus RTU: the chip is the client, the testbench a server that answers.

The repository's RS-485 sender (test/rs485_config.py, data on pin0, driver enable on pin1) and
the UART receiver of test/fabric_config.py (in0, RX FIFO 1), as they were. The messages and
their checksums are the host's work.
"""
import fabric_config
import rs485_config
from chipmunk import Config
from rs485_config import modbus

c = Config()
for kind, args, kwargs in rs485_config.c.calls:
    getattr(c, kind)(*args, **kwargs)
fabric_config.uart_receive(c)

READ, READ_ANSWER = modbus(1, 3, [0, 0x6B, 0, 3]), modbus(1, 3, [6, 0x02, 0x2B, 0, 0, 0, 0x64])
WRITE = modbus(1, 6, [0, 1, 0, 3])  # the server sends the same back
assert READ == [1, 3, 0, 0x6B, 0, 3, 0x74, 0x17]  # the standard's example
FILES = {"messages": [len(READ), *READ, len(READ_ANSWER), *READ_ANSWER, len(WRITE), *WRITE, len(WRITE), *WRITE]}
RATE = 2_000_000
DECODE = "uart:tx=0:rx=2:baudrate=115200,modbus"
MORE = ["-A", "modbus"]
WANT = ["Slave ID: 1", "Function 3: Read Holding Registers", "Start at address 0x6B", "Read 3 units of data", "CRC correct",
        "Function 3: Read Holding Registers", "Byte count: 6", "0x022B / 555", "0x0000 / 0", "0x0064 / 100", "CRC correct",
        "Function 6: Write Single Register", "Address 0x1", "Register Value 0x3 / 3", "CRC correct",
        "Function 6: Write Single Register", "Address 0x1", "Register Value 0x3 / 3", "CRC correct"]
