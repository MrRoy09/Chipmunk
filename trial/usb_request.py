"""USB requests, low speed: the same run as trial/usb_signalling.py, read two layers up. The computer asks for the
device descriptor; the chip is the device and gives its first 8 bytes."""
from usb_signalling import FILES, RATE, c  # noqa: F401

BENCH = "usb_signalling"
DECODE = "usb_signalling:dp=0:dm=1:signalling=low-speed,usb_packet:signalling=low-speed,usb_request"
MORE = ["-A", "usb_request"]
WANT = ["SETUP in: [ 80 06 00 01 00 00 40 00 ][ 12 01 10 01 FF FF FF 08 ] : ACK"]
