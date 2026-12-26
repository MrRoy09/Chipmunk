"""Scripts for trial/onewire_script_tb.sv: a 1-Wire device's messages, for the repository's test/onewire_config.py."""
import onewire_config

c = onewire_config.c
BENCH = "onewire_script"
RATE = 6_000_000
READ_ROM, MATCH_ROM, SKIP_ROM = 0x33, 0x55, 0xCC


def crc8(data):
    r = 0
    for b in data:
        for i in range(8):
            r = r >> 1 ^ (0x8C if (r ^ b >> i) & 1 else 0)
    return r


def crc16(data):
    r = 0
    for b in data:
        for i in range(8):
            r = r >> 1 ^ (0xA001 if (r ^ b >> i) & 1 else 0)
    return list((r ^ 0xFFFF).to_bytes(2, "little"))


assert crc8([0x02, 0x1C, 0xB8, 0x01, 0, 0, 0]) == 0xA2  # the maker's example


def rom(family, serial):
    """The 8 bytes of a part's number, and how sigrok writes them."""
    data = [family, *serial.to_bytes(6, "little")]
    data.append(crc8(data))
    return data, f"0x{int.from_bytes(bytes(data), 'little'):016x}"


def talk(*data, back=()):
    """A reset, the bytes, and as many read as the device has to say."""
    return [len(data) + len(back), *data, *[0xFF] * len(back), *data, *back]


def wait(us):
    return [0xFFFD, us]


def script(*parts):
    return {"script": [n for part in parts for n in part] + [0xFFFF]}


def decode(name):
    return "onewire_link:owr=0,onewire_network" + (f",{name}" if name else "")
