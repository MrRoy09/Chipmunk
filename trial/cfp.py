"""CFP, a 100 Gbit/s optical module: the chip is the computer it sits in and reads what the module is, over MDIO in
its later form (clause 45): one frame gives the address, the next reads. test/mdio_config.py as it was."""
import mdio_config

c = mdio_config.c
PORT, DEVICE = 1, 1


def frame(op, value=None):
    """op: 0 address, 3 read"""
    head = op << 12 | PORT << 7 | DEVICE << 2
    if value is None:
        return [255] * 4 + [head >> 8, head & 255 | 3, 255, 255], [255] * 5 + [0xFC, 0, 0]
    return [255] * 4 + [head >> 8, head & 255 | 2, value >> 8, value & 255], [255] * 8


REGISTERS = [(0x8000, 0x000E, "CFP NVR 1: Basic ID register"), (0x8001, 0x0092, "CFP NVR 1"), (0x8080, 0x0012, "CFP NVR 2: Extended ID register"), (0xA016, 0x0020, "CFP Module VR 1")]
FILES = {"frames": [n for a, v, _ in REGISTERS for (data, drive), is_read, value in ((frame(0, a), 0, a), (frame(3), 1, v))
                    for n in (*data, *drive, is_read, value >> 8, value & 255)]}
BENCH, RATE = "mdio45", 60_000_000
DECODE = "mdio:mdc=0:mdio=1,cfp"
WANT = [w for a, v, name in REGISTERS for w in (f"ADDR: {a:04X}", f"READ:  {v:04X}", name)]
WANT.insert(3, "Module identifier: CFP")
