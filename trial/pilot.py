"""Not part of the sample: checks the trial's own tools with the UART sender of test/fabric_config.py."""
import fabric_config
from chipmunk import Config

c = Config()
fabric_config.uart_send(c)
RATE = 1_000_000
DECODE = "uart:rx=3:baudrate=115200"
WANT = ["uart-1: 48", "uart-1: 69", "uart-1: A5"]
