"""USB signalling, low speed: the chip is a device, the testbench a computer's port.

test/usb_config.py as it was written the day before the draw. The port sets the device up the
way a computer starts with any device: it asks for the device descriptor, the host program
has queued the first 8 bytes of one, the chip sends them when asked, and so on.
"""
import usb_config as usb

c = usb.c
DESCRIPTOR = [18, 1, 0x10, 0x01, 0xFF, 0xFF, 0xFF, 8]    # the first 8 bytes of a device descriptor; FF needs stuffed bits
GET_DESCRIPTOR = [0x80, 6, 0, 1, 0, 0, 64, 0]


def sends(packet):
    return [1, len(packet), *packet]


def queue(packet):
    return [2, len(packet), *packet]


SCRIPT = (
    [3, 20] + sends(usb.token(usb.SETUP, 0)) + [3, 3] + sends(usb.packet(usb.DATA0, GET_DESCRIPTOR)) + [3, 30]  # the chip: ACK
    + sends(usb.token(usb.IN, 0)) + [3, 30]                                                                   # nothing queued yet: NAK
    + queue(usb.packet(usb.DATA1, DESCRIPTOR)) + [3, 20]
    + sends(usb.token(usb.IN, 0)) + [3, 110] + sends([0x80, usb.ACK]) + [3, 20]                               # the chip: DATA1
    + sends(usb.token(usb.OUT, 0)) + [3, 3] + sends(usb.packet(usb.DATA1, [])) + [3, 30]                      # the chip: ACK
    + sends(usb.token(usb.IN, 5)) + [3, 30]                                                                   # another device: silence
    + [0])
FILES = {"script": SCRIPT}
RATE = 60_000_000
DECODE = "usb_signalling:dp=0:dm=1:signalling=low-speed"
WANT = ["Reset"] + ["SOP", "EOP"] * 6 + ["SOP", "Stuff bit: 0", "Stuff bit: 0", "EOP"] + ["SOP", "EOP"] * 5
