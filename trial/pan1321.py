"""PAN1321 Bluetooth module on a UART: the chip names it, sets the PIN and sends data; the module answers."""
from uart_script import *  # noqa: F403

c, FLAGS = setup(115200)
OK = b"OK\r\n"
FILES = script((b"AT+JRES\r\n", b"ROK\r\n"), (b"AT+JSEC=3,1,2,04,1234\r\n", OK), (b"AT+JSLN=08,chipmunk\r\n", OK), (b"AT+JAAC=1\r\n", OK),
               (b"AT+JSDA=5,hello\r\n", OK), (b"AT+JSDA=1,x\r\n", b"ERR=4\r\n"))
RATE = 2_000_000
DECODE, MORE = decode(115200, "pan1321"), ["-A", "pan1321"]
ACK = "Device acknowledged last command"
WANT = ["Triggering a software reset", "Device initialized correctly", 'Host set the Bluetooth PIN to "1234"', ACK, 'Host set the Bluetooth name to "chipmunk"', ACK,
        "Auto-accept new connections", ACK, "Sending 5 data bytes: 68 65 6c 6c 6f", ACK, "Sending 1 data bytes: 78", "Device sent error code 4"]
ALLOW = ["pan1321-1: Device sent error code 4"]  # the module refuses the last message on purpose
