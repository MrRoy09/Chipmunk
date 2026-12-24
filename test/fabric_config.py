"""UART, SPI controller and I2C controller on one chip at once, for fabric_tb.sv and test.py."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402


def spi(c):
    # SPI controller, 10 MHz, lane 0. SCK pin0, MOSI pin1, MISO in1, CS pin2.
    c.cnt(0, period=2, start="go0", en="glue10")
    c.cnt(1, period=7, start="go0", en="glue1")
    c.glue(0, lambda tick, sck: sck ^ tick, "cnt0", "glue0")                                       # SCK
    c.glue(1, lambda tick, sck: tick & sck, "cnt0", "glue0")                                       # shift
    c.glue(10, lambda b, go, done, e: (b | go) & (1 ^ (done & e)), "glue10", "go0", "cnt1", "txempty0")  # busy
    c.glue(3, lambda go, done, e: go | done & (1 ^ e), "go0", "cnt1", "txempty0")                  # load
    c.glue(4, lambda done: done, "cnt1")                                                           # save
    c.glue(8, lambda b, go, done, e: 1 ^ (b | go) & (1 ^ (done & e)), "glue10", "go0", "cnt1", "txempty0")  # CS
    c.shr(0, load="glue3", shift="glue1", din="in1.level", push="glue4")
    c.pin(0, out="glue0", oe=1)
    c.pin(1, out="shr0", oe=1)
    c.pin(2, out="glue8", oe=1, idle_high=1)


def uart_receive(c):
    # UART receive, 115200, lane 1, in0. GLUE 9 remembers busy.
    c.glue(5, lambda fall, busy: fall & (1 ^ busy), "in0.fall", "glue9")                             # start
    c.glue(9, lambda start, b, done: start | b & (1 ^ done), "glue5", "glue9", "cnt3")             # busy
    c.glue(7, lambda done: done, "cnt3")                                                           # save
    c.cnt(2, period=519, start_value=260, start="glue5", en="glue9")
    c.cnt(3, period=8, start="glue5", en="cnt2")
    c.shr(1, lsb_first=1, shift="cnt2", din="in0.level", push="glue7")


def i2c(c, go="go2", load="glue16", link=None):
    # I2C controller, 380 kHz, lane 2. SCL pin4, SDA pin5.
    # Write: queue address*2, then the data. Read: queue address*2+1, then one 0xFF
    # per byte wanted. RX FIFO 2 gets every byte on the wire, the address first.
    # FSM outputs: 0 SDA level, 1 SDA from SHR, 2 SCL level, 3 SCL running
    # 0 and 1 together: SDA low while TX FIFO 2 has more, else let go (the answer to a read)
    # 1 and 2 together: this byte is the address
    c.cnt(6, period=78, start=go, en=1)
    c.cnt(7, period=7, start=go, en="glue14")
    c.fsm(2, [go, "cnt6", "glue13", "cnt7", "glue15", "glue19"], {
        "idle":    (go, "start a", 0b0101),
        "start a": ("cnt6", "start b", 0b0100),
        "start b": ("cnt6", "address", 0b0000),
        "address": ("cnt7", "ack", 0b1110),
        "byte":    ("cnt7", "glue19", "answer", "ack", 0b1010),
        "ack":     ("glue13", "glue15", "byte", "stop a", 0b1001),
        "answer":  ("glue13", "glue15", "byte", "stop a", 0b1011),
        "stop a":  ("cnt6", "stop b", 0b0000),
        "stop b":  ("cnt6", "idle", 0b0100),
    })
    c.glue(12, lambda run, lvl, tick, scl: scl ^ tick if run else lvl, "fsm2.3", "fsm2.2", "cnt6", "glue12")  # SCL
    c.glue(13, lambda tick, scl: tick & scl, "cnt6", "glue12")                                       # SCL falling
    c.glue(14, lambda tick, scl, data, lvl: tick & scl & data & (1 ^ lvl), "cnt6", "glue12", "fsm2.1", "fsm2.0")  # shift
    c.glue(15, lambda sda, empty: (1 ^ sda) & (1 ^ empty), "pin5.level", "txempty2")               # answered, more
    c.glue(16, lambda f, ok, shift, lvl: f & ok & (1 ^ shift) & (1 ^ lvl), "glue13", "glue15", "glue14", "fsm2.2")  # load
    c.glue(17, lambda data, bit, lvl, empty: (empty if lvl else bit) if data else lvl,
           "fsm2.1", "shr2", "fsm2.0", "txempty2")                                                 # SDA
    # Reading: follows SDA during the address, so it keeps the last bit. From the pin,
    # which lags: the SHR has already moved on when the address state ends.
    c.glue(19, lambda data, addr, sda, y: sda if data & addr else y, "fsm2.1", "fsm2.2", "pin5.level", "glue19")
    # Save the byte 1.5 half periods into the 9th clock. SCL falling restarts the count;
    # when idle that comes every half period, so it never gets there.
    c.cnt(9, period=118, start="glue13", en="fsm2.0")
    c.shr(2, load=load, shift="glue14", din="pin5.level", push="cnt9", link=link)
    c.pin(4, out="glue12", oe=1, open_drain=1)
    c.pin(5, out="glue17", oe=1, open_drain=1)


def uart_send(c):
    # UART send, 115200, lane 3, pin3.
    c.cnt(8, period=519, start="go3", en=1)
    c.shr(3, lsb_first=1, start_bit=1, load="go3", shift="cnt8", din=1)
    c.pin(3, out="shr3", oe=1, idle_high=1)


c = Config()
for add in (spi, uart_receive, i2c, uart_send):
    add(c)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
