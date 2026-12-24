"""I2C to UART converter, both ways, for i2c_uart_tb.sv. No host once it is set up.

  I2C target 0x42 (SCL pin1, SDA pin2, up to 400 kHz), block 0
  UART 115200 8N1, out on pin3 (block 1) and in on in4 (block 2)

Bytes written over I2C go out on the UART, 16 at a time at most: the UART is 4 times slower.
Bytes from the UART wait for an I2C read, 16 of them; out0 is high while there is one.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
import bridge_config  # noqa: E402
import i2c_target_config  # noqa: E402
from chipmunk import Config  # noqa: E402
from place import move  # noqa: E402

c = Config()
move(c, i2c_target_config.target(0x42, link=5), 0)
bridge_config.uart_send(c, link=0)
receive = Config()
bridge_config.uart_receive(receive)
move(c, receive, 2, in0="in4")
# All GLUEs of block 0 are taken, so its other FSM looks at the queue.
c.fsm(1, ["1", "txempty0"], {
    "none": ("1", "txempty0", "none", "some", 0),
    "some": ("1", "txempty0", "none", "some", 1),
})
c.out(0, "fsm1.0")

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
