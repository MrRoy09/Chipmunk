"""CAN to UART converter, for can_uart_tb.sv: a 1 Mbit/s CAN bus on a computer's serial port.
No host once it is set up.

  CAN listener (pin4, from the RXD of a transceiver), block 1
  UART 2 Mbaud 8N1 out on pin6, block 2

can_listen_config.parse() turns the bytes back into frames. The UART keeps up with a full bus.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
import bridge_config  # noqa: E402
import can_listen_config  # noqa: E402
from chipmunk import Config  # noqa: E402
from place import move  # noqa: E402

c = Config()
can_listen_config.add(c)
send = Config()
bridge_config.uart_send(send, link=2, bit=30)
move(c, send, 2)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
