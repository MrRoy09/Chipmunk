"""UART, SPI controller and I2C controller on one chip at once, for fabric_tb.sv and test.py."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config  # noqa: E402

c = Config()

# SPI controller, 10 MHz, lane 0. SCK pin0, MOSI pin1, MISO pin2, CS pin7.
c.cnt(0, period=2, start="go0", en="glue2")
c.cnt(1, period=7, start="go0", en="glue1")
c.glue(0, lambda tick, sck: sck ^ tick, "cnt0", "glue0")                                       # SCK
c.glue(1, lambda tick, sck: tick & sck, "cnt0", "glue0")                                       # shift
c.glue(2, lambda b, go, done, e: (b | go) & (1 ^ (done & e)), "glue2", "go0", "cnt1", "txempty0")  # busy
c.glue(3, lambda go, done, e: go | done & (1 ^ e), "go0", "cnt1", "txempty0")                  # load
c.glue(4, lambda done: done, "cnt1")                                                           # save
c.glue(14, lambda b, go, done, e: 1 ^ (b | go) & (1 ^ (done & e)), "glue2", "go0", "cnt1", "txempty0")  # CS
c.shr(0, load="glue3", shift="glue1", din="pin2.level", push="glue4")
c.pin(0, out="glue0", oe=1)
c.pin(1, out="shr0", oe=1)
c.pin(7, out="glue14", oe=1)

# UART receive, 115200, lane 1, pin3. The FSM remembers busy.
c.fsm(0, ["glue5", "cnt3"], {"idle": ("glue5", "busy", 0), "busy": ("cnt3", "idle", 1)})
c.glue(5, lambda fall, busy: fall & (1 ^ busy), "pin3.fall", "fsm0.0")                         # start
c.glue(7, lambda done: done, "cnt3")                                                           # save
c.cnt(2, period=519, start_value=260, start="glue5", en="fsm0.0")
c.cnt(3, period=8, start="glue5", en="cnt2")
c.shr(1, lsb_first=1, shift="cnt2", din="pin3.level", push="glue7")

# I2C controller, 380 kHz, lane 2. SCL pin4, SDA pin5.
# Write: queue address*2, then the data. Read: queue address*2+1, then one 0xFF
# per byte wanted. RX FIFO 2 gets every byte on the wire, the address first.
# FSM outputs: 0 SDA level, 1 SDA from SHR, 2 SCL level, 3 SCL running
# 0 and 1 together: SDA low while TX FIFO 2 has more, else let go (the answer to a read)
# 1 and 2 together: this byte is the address
c.cnt(4, period=78, start="go2", en=1)
c.cnt(5, period=7, start="go2", en="glue10")
c.fsm(1, ["go2", "cnt4", "glue9", "cnt5", "glue11", "glue15"], {
    "idle":    ("go2", "start a", 0b0101),
    "start a": ("cnt4", "start b", 0b0100),
    "start b": ("cnt4", "address", 0b0000),
    "address": ("cnt5", "ack", 0b1110),
    "byte":    ("cnt5", "glue15", "answer", "ack", 0b1010),
    "ack":     ("glue9", "glue11", "byte", "stop a", 0b1001),
    "answer":  ("glue9", "glue11", "byte", "stop a", 0b1011),
    "stop a":  ("cnt4", "stop b", 0b0000),
    "stop b":  ("cnt4", "idle", 0b0100),
})
c.glue(8, lambda run, lvl, tick, scl: scl ^ tick if run else lvl, "fsm1.3", "fsm1.2", "cnt4", "glue8")  # SCL
c.glue(9, lambda tick, scl: tick & scl, "cnt4", "glue8")                                       # SCL falling
c.glue(10, lambda tick, scl, data, lvl: tick & scl & data & (1 ^ lvl), "cnt4", "glue8", "fsm1.1", "fsm1.0")  # shift
c.glue(11, lambda sda, empty: (1 ^ sda) & (1 ^ empty), "pin5.level", "txempty2")               # answered, more
c.glue(12, lambda f, ok, shift, lvl: f & ok & (1 ^ shift) & (1 ^ lvl), "glue9", "glue11", "glue10", "fsm1.2")  # load
c.glue(13, lambda data, bit, lvl, empty: (empty if lvl else bit) if data else lvl,
       "fsm1.1", "shr2", "fsm1.0", "txempty2")                                                 # SDA
# Reading: follows SDA during the address, so it keeps the last bit. From the pin,
# which lags: the SHR has already moved on when the address state ends.
c.glue(15, lambda data, addr, sda, y: sda if data & addr else y, "fsm1.1", "fsm1.2", "pin5.level", "glue15")
# Save the byte 1.5 half periods into the 9th clock. SCL falling restarts the count;
# when idle that comes every half period, so it never gets there.
c.cnt(7, period=118, start="glue9", en="fsm1.0")
c.shr(2, load="glue12", shift="glue10", din="pin5.level", push="cnt7")
c.pin(4, out="glue8", oe=1, open_drain=1)
c.pin(5, out="glue13", oe=1, open_drain=1)

# UART send, 115200, lane 3, pin6.
c.cnt(6, period=519, start="go3", en=1)
c.shr(3, lsb_first=1, start_bit=1, load="go3", shift="cnt6", din=1)
c.pin(6, out="shr3", oe=1)

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
