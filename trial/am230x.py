"""AM2302 / DHT22: the chip asks the sensor for a reading and takes its 5 bytes; the testbench is the sensor.

test/dht22_config.py as the repository had it. So the bits that sigrok reads are the testbench's;
the chip's part of the wire is the request, and the testbench checks that the chip read the same 5 bytes.
"""
import dht22_config

c = dht22_config.c
READINGS = [[0x02, 0x8C, 0x01, 0x5F, 0xEE], [0x02, 0x8C, 0x80, 0x65, 0x73]]  # the datasheet's: 65.2 %, 35.1 C and -10.1 C
assert [dht22_config.parse(r) for r in READINGS] == [(65.2, 35.1), (65.2, -10.1)]
FILES = {"readings": [b for r in READINGS for b in r]}
RATE = 1_000_000
DECODE = "am230x:sda=0"
WANT = ["Start", "Response", "Byte: 0x02", "Byte: 0x8c", "Humidity: 65.2 %", "Byte: 0x01", "Byte: 0x5f", "Temperature: 35.1 °C",
        "Byte: 0xee", "Checksum: OK", "End",
        "Start", "Response", "Humidity: 65.2 %", "Temperature: -10.1 °C", "Checksum: OK", "End"]
