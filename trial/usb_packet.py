"""USB packets, low speed: the same run as trial/usb_signalling.py, read one layer up."""
from usb_signalling import FILES, RATE, c  # noqa: F401

BENCH = "usb_signalling"
DECODE = "usb_signalling:dp=0:dm=1:signalling=low-speed,usb_packet:signalling=low-speed"
MORE = ["-A", "usb_packet"]
WANT = ["SETUP ADDR 0 EP 0", "DATA0 [ 80 06 00 01 00 00 40 00 ]", "PID: ACK",    # the chip takes the request
        "IN ADDR 0 EP 0", "PID: NAK",                                          # and has no answer yet
        "IN ADDR 0 EP 0", "DATA1 [ 12 01 10 01 FF FF FF 08 ]", "PID: ACK",     # now it has
        "OUT ADDR 0 EP 0", "DATA1 [ ]", "PID: ACK",
        "IN ADDR 5 EP 0"]
LAST = "IN ADDR 5 EP 0"  # the chip keeps quiet when another device is asked
