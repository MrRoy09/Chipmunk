"""HDCP on a monitor cable's I2C, 100 kHz: the chip asks for the version, sends AKE_Init, asks for the status and reads a message."""
from i2c_script import *  # noqa: F403
from i2c_script import slow as c  # noqa: F401

SINK = 0x3A
TX = [0x00] * 5 + [n * 31 + 7 & 0xFF for n in range(8)]  # AKE_Init: r_tx, then the sender's abilities
FILES = script(write(SINK, 0x50), read(SINK, 0x04), STOP, write(SINK, 0x60, 2, *TX[5:], 2, 0, 0), STOP,
               write(SINK, 0x70), read(SINK, 0x21, 0x00), STOP, write(SINK, 0x80), read(SINK, 7, *range(0x40, 0x60)), STOP,
               write(SINK, 0x41), read(SINK, 0x00, 0x10), STOP)
DECODE, MORE = decode("hdcp"), ["-A", "hdcp"]
WANT = ["HDCP2", "Write_Message, AKE_Init", "RxStatus, reauth False, ready False, length 33",
        "Read_Message, AKE_Send_H_prime", "1.4 Bstatus, 0 devices, depth 0, hdmi mode True"]
