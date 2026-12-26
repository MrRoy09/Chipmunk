"""Scripts for trial/uart_script_tb.sv: messages over a UART, both ways, with the repository's RS-485
sender (test/rs485_config.py) and UART receiver (test/fabric_config.py) at any speed."""
import fabric_config
import rs485_config
from chipmunk import Config

BENCH = "uart_script"


def setup(baud):
    """The settings and the testbench's arguments."""
    bit = round(60e6 / baud)
    receive = Config()
    fabric_config.uart_receive(receive)
    c = Config()
    for kind, args, kwargs in rs485_config.c.calls + receive.calls:
        if kind == "cnt" and args[0] == 0:
            kwargs = {**kwargs, "period": bit - 1}
        if kind == "cnt" and args[0] == 2:
            kwargs = {**kwargs, "period": bit - 1, "start_value": bit // 2}
        getattr(c, kind)(*args, **kwargs)
    return c, [f"+bit={bit}"]


def script(*turns):
    """turns: (bytes the chip sends, bytes it is sent)"""
    return {"script": [n for sent, back in turns for n in (len(sent), *sent, len(back), *back)] + [0xFFFF]}


def decode(baud, name, options=""):
    return f"uart:tx=0:rx=2:baudrate={baud},{name}{options}"
