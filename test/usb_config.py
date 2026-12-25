"""A low-speed USB device, 1.5 Mbit/s, for test.py. D+ is pin0 and D- is pin1; D- also needs
the usual 1.5 kOhm to 3.3 V that tells a host "low speed device here".

The chip does what has to happen within a few bit times, the host does the rest:

  chip   finds the bits (a bit is 40 clocks), takes out the stuffed ones, and gives every
         packet on the wire to RX FIFO 0, SYNC byte (80) first. Its own packets too.
         After a SETUP or OUT to its address and the DATA that follows, it sends ACK.
         After an IN to its address it sends the packet waiting in the TX FIFO, or NAK if
         there is none. ACK and NAK start 2.2 to 3.2 bit times after the end of the host's
         packet and a queued packet 4.2 to 5.2; a device has 6.5.
  host   reads the packets and decides what to answer. It queues one whole packet, SYNC to
         checksum, as packet() gives it: one push to lane 2, at an SPI clock of 2 MHz or more.
         A new address is one register: address().

Units. All of block 0, and a little of block 1 to make the TX FIFO 16 bytes long (a packet has
up to 12): bytes pushed to lane 2 go through SHR 2 into RX FIFO 2, which feeds TX FIFO 1.

Not done: the chip answers before the checksum of a packet is checked, so the host cannot
refuse a damaged one. Every endpoint shares the one TX FIFO. A bus reset is not reported.
Between packets the bus must not be still for longer than 1 ms; a host's keep-alive sees to it.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
from chipmunk import Config, address as register  # noqa: E402

BIT = 40                     # clocks
SAMPLE = 20                  # look at a bit this long after an edge
TURN = 100                   # from the middle of the last bit of the host's end of packet to "may answer"
OE, DATA, SE0, K = 1, 2, 4, 8  # FSM outputs: drive the wires; bits come from the SHR; both low; D+ high
OUT, IN, SETUP, DATA0, DATA1, ACK, NAK, STALL = 0xE1, 0x69, 0x2D, 0xC3, 0x4B, 0xD2, 0x5A, 0x1E


def levels(pid):
    """SYNC and a PID as the wire shows them, one entry per bit: 1 is D+ high. A 0 changes the wire."""
    level, out = 0, []
    for b in [0] * 7 + [1] + [pid >> i & 1 for i in range(8)]:
        level ^= 1 ^ b
        out.append(level)
    return out


def device(address=0):
    c = Config()
    # ---- in: D- is high when nothing is sent, like a UART wire ----
    c.cnt(4, period=BIT - 1, start_value=BIT - SAMPLE + 1, start="pin1.fall", en=1)   # bit time; every falling edge sets it right
    c.cnt(5, period=6, start="glue2", en="cnt4")                 # bits since the last change; ticks at the bit after six 1s
    c.cnt(3, period=7, start="glue4", en="glue3")                # 8 bits
    c.cnt(2, period=65535, start_value=65535 - TURN, start="glue4", en=1)  # once, TURN clocks after an end of packet
    # The bit before. Not taken at a tick in the very clock a packet begins: the timer runs on
    # between packets, and that tick would take the first bit of SYNC as "the bit before" itself.
    c.glue(0, lambda tick, wire, y, fall: wire if tick & (1 ^ fall) else y, "cnt4", "pin1.level", "glue0", "pin1.fall")
    c.glue(1, lambda wire, before: 1 ^ wire ^ before, "pin1.level", "glue0")                           # no change is a 1
    c.glue(2, lambda tick, wire, before, busy: tick & (wire ^ before) | (1 ^ busy),
           "cnt4", "pin1.level", "glue0", "glue5")                                                     # a 0: count 1s again
    c.glue(3, lambda tick, stuffed, busy: tick & (1 ^ stuffed) & busy, "cnt4", "cnt5", "glue5")        # a real bit: shift
    c.glue(4, lambda tick, p, m: tick & (1 ^ p) & (1 ^ m), "cnt4", "pin0.level", "pin1.level")         # both low: end of packet
    c.glue(5, lambda y, fall, end: (y | fall) & (1 ^ end), "glue5", "pin1.fall", "glue4")              # in a packet
    # The comparator looks one bit early, when the 7 address bits are in the upper 7 of the SHR.
    c.shr(0, lsb_first=1, shift="glue3", din="glue1", push="cnt3", match=address << 1, mask=0xFE)

    # ---- out ----
    c.cnt(0, period=BIT - 1, en=1)                               # bit time
    c.cnt(1, period=6, start="glue6", en="cnt0")                 # the same count of 1s; ticks where a 0 must be stuffed
    c.glue(6, lambda tick, d, stuff, data: tick & ((1 ^ d) | stuff | (1 ^ data)),
           "cnt0", "shr1", "cnt1", "fsm0.1")                                                           # this bit changes the wire
    c.glue(7, lambda oe, y, change: oe & (y ^ change), "fsm0.0", "glue7", "glue6")                      # the wire: 1 is D+ high
    c.glue(8, lambda tick, stuff, data: tick & (1 ^ stuff) & data, "cnt0", "cnt1", "fsm0.1")            # next bit
    # A byte of its own packet has come back in: next byte. Before the first, the FSM asks for it.
    c.glue(9, lambda byte, tick, data, oe: data & (byte | tick & (1 ^ oe)), "cnt3", "cnt0", "fsm0.1", "fsm0.0")
    c.glue(10, lambda se0, data, wire, k: (1 ^ se0) & (wire if data else k), "fsm0.2", "fsm0.1", "glue7", "fsm0.3")      # D+
    c.glue(11, lambda se0, data, wire, k: (1 ^ se0) & (1 ^ (wire if data else k)), "fsm0.2", "fsm0.1", "glue7", "fsm0.3")  # D-
    c.shr(1, lsb_first=1, load="glue9", shift="glue8", din=1, link=2)
    c.pin(0, out="glue10", oe="fsm0.0")
    c.pin(1, out="glue11", oe="fsm0.0")

    # ---- what to answer. bit: a real bit came, value: what it is, byte: 8 of them, mine: the address fits ----
    bit, value, byte, mine, empty, tick, stuff, turn = "glue3", "glue1", "cnt3", "match0", "txempty1", "cnt0", "cnt1", "cnt2"
    rows = {
        "idle":   (byte, "pid0", 0),                    # SYNC is in
        "pid0":   (bit, value, "pid1", "skip", 0),      # the PID, lowest bit first. x0: a handshake
        "pid1":   (bit, value, "skip", "pid2", 0),      # 11: data nobody asked for
        "pid2":   (bit, value, "out_a", "pid3", 0),     # 1101: SETUP
        "pid3":   (bit, value, "in_a", "out_a", 0),     # 1001: IN, 0001: OUT
        "out_a":  (byte, "out_b", 0),                   # the rest of the PID
        "out_b":  (byte, mine, "out_c", "skip", 0),     # the address
        "out_c":  (byte, "out_d", 0),                   # the end of the token
        "out_d":  (byte, "out_p0", 0),                  # the SYNC of the packet that follows
        "out_p0": (bit, value, "out_p1", "skip", 0),    # it must be DATA0 or DATA1: 11
        "out_p1": (bit, value, "out_e", "skip", 0),
        "out_e":  (turn, "out_w", 0),
        "out_w":  (tick, "ack0", 0),
        "in_a":   (byte, "in_b", 0),
        "in_b":   (byte, mine, "in_e", "skip", 0),
        "in_e":   (turn, "in_w", 0),
        "in_w":   (tick, empty, "nak0", "first", 0),
        # A packet from the FIFO. The SHR still holds 1s from the last time, which leave the wire alone.
        "first":  (tick, "sync", DATA),                 # asks for the first byte
        "sync":   (byte, "more", OE | DATA),            # by now the rest of the packet has arrived
        "more":   (empty, "last", OE | DATA),           # until the last byte is in the SHR
        "last":   (byte, "end", OE | DATA),
        "end":    (tick, stuff, "stuffed", "se0", OE | DATA),  # six 1s at the very end need their 0 too
        "se0":    (tick, "se1", OE | SE0),
        "se1":    (tick, "j", OE | SE0),
        "j":      (tick, "idle", OE),
        "stuffed": (tick, "se0", OE | DATA),
        "skip":   (turn, "idle", 0),                    # not for us: until it is over
    }
    for name, pid in (("nak", NAK), ("ack", ACK)):
        wire = levels(pid)
        for i, k in enumerate(wire):
            rows[f"{name}{i}"] = (tick, f"{name}{i + 1}" if i + 1 < len(wire) else "se0", OE | K * k)
    c.fsm(0, [bit, value, byte, mine, empty, tick, stuff, turn], rows)

    # ---- block 1: bytes pushed to lane 2 move on to RX FIFO 2 as fast as they come ----
    c.glue(12, lambda y, empty, full: (1 ^ y) & (1 ^ empty) & (1 ^ full), "glue12", "txempty2", "rxfull2")  # take one
    c.glue(13, lambda took: took, "glue12")                                                                # hand it on
    c.shr(2, load="glue12", push="glue13")
    return c


# ---- the host's side ----

def crc16(data):
    crc = 0xFFFF
    for byte in data:
        for i in range(8):
            crc = (crc << 1 & 0xFFFF) ^ (0x8005 if (crc >> 15) ^ (byte >> i & 1) else 0)
    return int(f"{crc ^ 0xFFFF:016b}"[::-1], 2)  # sent complemented, highest bit first


def crc5(value):
    """Of the 11 bits of address and endpoint."""
    crc = 0x1F
    for i in range(11):
        crc = (crc << 1 & 0x1F) ^ (0x05 if (crc >> 4) ^ (value >> i & 1) else 0)
    return int(f"{crc ^ 0x1F:05b}"[::-1], 2)


def packet(pid, data=()):
    """The bytes to push for a DATA0 or DATA1 packet, or for a lone STALL."""
    if pid == STALL:
        return [0x80, pid]
    return [0x80, pid, *data, *crc16(data).to_bytes(2, "little")]


def token(pid, address, endpoint=0):
    """What a host sends: for the testbench."""
    value = address | endpoint << 7
    return [0x80, pid, *(value | crc5(value) << 11).to_bytes(2, "little")]


def address(a):
    """The register writes that give the device a new address."""
    return [(register("shr", 0) + 5, a << 1)]


def packets(stream):
    """Cut the bytes read from RX FIFO 0 into packets, each without its SYNC: (list of packets,
    bytes left over that are not a whole packet yet). A data packet ends where its checksum fits."""
    found, stream = [], list(stream)
    while stream:
        if stream[0] != 0x80:
            stream.pop(0)  # lost our place: look for the next SYNC
            continue
        if len(stream) < 2:
            break
        kind = stream[1] & 3
        if kind == 2:  # a handshake
            n = 2
        elif kind == 1:  # a token
            n = 4
        else:
            n = next((n + 4 for n in range(9) if len(stream) >= n + 4
                      and crc16(stream[2:2 + n]) == int.from_bytes(bytes(stream[2 + n:4 + n]), "little")), None)
            if n is None and len(stream) >= 12:
                stream.pop(0)  # damaged
                continue
        if n is None or len(stream) < n:
            break
        found.append(stream[1:n])
        del stream[:n]
    return found, stream


c = device()

if __name__ == "__main__":
    for addr, byte in c.writes():
        print(f"{addr:03x}{byte:02x}")
