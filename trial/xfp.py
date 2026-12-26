"""XFP, a 10 Gbit optical module, on I2C, 100 kHz: the chip reads its 256 bytes, status first, then what it is."""
from i2c_script import *  # noqa: F403
from i2c_script import slow as c  # noqa: F401

LOW, HIGH = [0] * 128, [0] * 128
LOW[0] = 0x06                       # an XFP
LOW[2:4] = [0x4B, 0x00]             # too hot from 75 C
LOW[96:98] = [0x23, 0x80]           # it is at 35.5 C
LOW[127] = 1                        # page 1 is above


def put(at, data):
    HIGH[at - 128:at - 128 + len(data)] = data


put(128, [0x06, 0x50, 0x07, 0x40, 0, 0, 0, 0, 0, 0, 0, 0x80, 99, 111, 10])
put(148, b"CHIPMUNK OPTICS ")
put(165, [0x00, 0x1B, 0x21])
put(168, b"CM-XFP-10G-LR   ")
put(184, b"A1")
put(186, [0x66, 0x58, 0x0F, 0xA0, 70])
put(192, [125, 150, 0x35, 0x00])
put(196, b"SN20261226      ")
put(212, b"261226  ")
FILES = script(write(0x50, 0), read(0x50, *LOW), STOP, write(0x50, 128), read(0x50, *HIGH), STOP)
DECODE, MORE = decode("xfp"), ["-A", "xfp=fieldnames-and-values"]
WANT = ["Module identifier: XFP", "75.0 C", "35.5 C", "Module identifier: XFP", "Power level 2 module", "Minimum bit rate: 9.900 GB/s",
        "Maximum bit rate: 11.100 GB/s", "Link length (SMF): 10 km", "Vendor: CHIPMUNK OPTICS", "Vendor OUI: 00-1B-21",
        "Vendor part number: CM-XFP-10G-LR", "Vendor revision: A1", "Wavelength: 1310 nm", "Maximum case temperature: 70 C",
        "Vendor serial number: SN20261226", "Manufacturing date: 2026-12-26"]
ALLOW = ["xfp-1: Link length (copper): (unknown)"]  # what the decoder says for "no copper cable", which is meant
