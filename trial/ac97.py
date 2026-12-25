"""AC'97: the chip is the controller of an AC-link, the testbench the codec.

The codec gives BIT_CLK, 12.288 MHz, on in0 and its data on in1. The chip gives SYNC on pin0
and SDATA_OUT on pin1; RESET# on pin2 stays high. A frame is 256 bits: a tag of 16 and 12 slots
of 20. Every unit steps on the rising edges of BIT_CLK as the chip sees them, 2 to 3 clocks
late, so a pin changes 9 to 43 ns after the falling edge that the codec used and is still at
least 38 ns before the next one.

GO 0 once, after the settings, puts the counters in step and lets RESET# go high; the wire
needs a resistor to ground for the time before.
To send a frame: push its first bytes to lane 2 (up to 16, the rest of the frame is 0), then
GO 1. It goes out with the next SYNC. Frames nobody asked for are all 0, which a codec takes as
"nothing". Of the frame after each one sent, where the answer to a read comes, RX FIFO 1 gets
8 bytes: the last byte of the frame before, then the codec's tag, slot 1 and slot 2.
"""
from fit import Draft, fit

c = Draft()
c.cnt(0, period=15, start="go0", en="in0.rise")                       # 16 bits
c.cnt(1, period=15, start="go0", en="cnt0")                           # 16 of those: a frame
c.cnt(2, period=7, start_value=7, start="go0", en="in0.rise")         # a byte, one bit after the frame counter
c.glue(0, lambda b, y, a: b | y & (1 ^ a), "cnt1", "glue0", "cnt0")   # SYNC: 16 bits from the end of a frame
c.glue(1, lambda go, y, snd: go | y & (1 ^ snd), "go1", "glue1", "glue3")  # the host has a frame ready
c.glue(2, lambda b, ready, y, byte: b & ready | y & (1 ^ byte), "cnt1", "glue1", "glue2", "cnt2")  # it starts at the next byte
c.glue(3, lambda byte, empty, first, y: (1 ^ empty) & (first | y) if byte else y,
       "cnt2", "txempty0", "glue2", "glue3")                          # sending
c.glue(4, lambda byte, empty, first, snd: byte & (1 ^ empty) & (first | snd),
       "cnt2", "txempty0", "glue2", "glue3")                          # load
c.shr(0, load="glue4", shift="in0.rise", din=0, link=2)
c.pin(0, out="glue0", oe=1)
c.pin(1, out="shr0", oe=1)
c.glue(9, lambda go, y: go | y, "go0", "glue9")                       # RESET#
c.pin(2, out="glue9", oe=1)

# From the codec, taken as BIT_CLK falls.
c.glue(5, lambda byte, y, fall: byte | y & (1 ^ fall), "cnt2", "glue5", "in0.fall")  # the next bit ends a byte
c.glue(6, lambda snd, y, done: snd | y & (1 ^ done), "glue3", "glue6", "cnt3")       # a frame to keep
c.glue(7, lambda b, keep, y, done: b & keep | y & (1 ^ done), "cnt1", "glue6", "glue7", "cnt3")  # its first bytes
c.glue(8, lambda last, fall, keep: last & fall & keep, "glue5", "in0.fall", "glue7")  # store
c.cnt(3, period=7, en="glue8")                                        # 8 bytes
c.shr(1, shift="in0.fall", din="in1.level", push="glue8")

# 8 more bytes for the frame: TX FIFO 2 -> SHR 2 -> RX FIFO 2 -> TX FIFO 0.
c.glue(12, lambda y, empty, full: (1 ^ y) & (1 ^ empty) & (1 ^ full), "glue12", "txempty2", "rxfull2")
c.glue(13, lambda took: took, "glue12")
c.shr(2, load="glue12", push="glue13")
c = fit(c)


def frame(valid=(), slots={}):
    """The first bytes of a frame: slots is {number: 20 bits}."""
    bits = 1 << 255 | sum(1 << 255 - n for n in slots)
    for n, value in slots.items():
        bits |= value << 256 - 16 - 20 * n
    data = list(bits.to_bytes(32, "big"))
    while data[-1] == 0:
        data.pop()
    return data


def write(register, value):
    return frame(slots={1: register << 12, 2: value << 4})


def read(register):
    return frame(slots={1: 1 << 19 | register << 12})


WRITE, READ, SOUND = write(0x02, 0x0808), read(0x02), frame(slots={3: 0x12345, 4: 0xABCDE})
assert WRITE == [0xE0, 0x00, 0x02, 0x00, 0x00, 0x80, 0x80] and READ == [0xC0, 0x00, 0x82]
FILES = {"frames": [len(WRITE), *WRITE, len(READ), *READ, len(SOUND), *SOUND]}
RATE = 240_000_000
DECODE = "ac97:sync=0:out=1:rst=2:clk=3:in=4"
WANT = ["e000", "VALID: c00", "WRITE", "ADDR:  2", "DATA:  808",          # the chip writes a register
        "c000", "VALID: 800", "READ", "ADDR:  2",                        # asks for it
        "e000", "VALID: c00", "ADDR:  2", "REQ:   0", "DATA:  808",      # the codec answers
        "9800", "VALID: 300", "12345", "abcde"]                          # two samples
