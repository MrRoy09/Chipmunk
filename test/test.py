# SPDX-License-Identifier: Apache-2.0
"""Chip-level tests. Pins only, so they also run on the gate level netlist in CI.

Everything the chip does here was set up through its host SPI port.
"""

import copy
import random
import re
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, First, RisingEdge, Timer, ValueChange, with_timeout
from cocotb.utils import get_sim_time

sys.path.insert(0, str(Path(__file__).parent.parent / "host"))
sys.path.insert(0, str(Path(__file__).parent))
import chipmunk as cm  # noqa: E402
from bridge_config import c as BRIDGE  # noqa: E402
from can_config import c as CAN, frame_bits, frame_bytes, frame_length  # noqa: E402
import can_listen_config  # noqa: E402
from fabric_config import c as THREE_PROTOCOLS  # noqa: E402
from i2s_config import c as I2S  # noqa: E402
from onewire_config import c as ONEWIRE  # noqa: E402
from place import place  # noqa: E402
from protocols import PROTOCOLS  # noqa: E402
import dshot_config  # noqa: E402
import ethernet_config  # noqa: E402
import ethernet_rx_config  # noqa: E402
import hx711_config  # noqa: E402
import i2c_target_config  # noqa: E402
import jtag_config  # noqa: E402
import match_config  # noqa: E402
import ps2_config  # noqa: E402
import usb_config as usb  # noqa: E402
import wave_config  # noqa: E402
import waves  # noqa: E402
import wiegand_config  # noqa: E402
from spi_target_config import c as SPI_TARGET  # noqa: E402
from ws2812_config import c as WS2812  # noqa: E402

CLK_PS = 16668  # 60 MHz
QUIET = [0x00, 0x3F, 0x00, 0x00, 0x00]  # the answer to cm.status(): every FIFO empty, nothing lost
BIT_PS = 520 * CLK_PS  # 115200 baud


class Host:
    """An SPI controller whose clock has nothing to do with the chip's."""

    def __init__(self, dut, half_ps=97_000):  # about 5 MHz
        self.dut, self.half = dut, half_ps
        self.late = False  # take MISO as SCK falls: the chip answers up to 50 ns after the fall before

    def _drive(self, cs, sck, mosi):
        self.dut.ui_in.value = cs | sck << 1 | mosi << 2

    async def message(self, data):
        reply = []
        self._drive(0, 0, 0)
        await Timer(2 * self.half, "ps")
        for byte in data:
            got = 0
            for i in range(7, -1, -1):
                bit = byte >> i & 1
                self._drive(0, 0, bit)
                await Timer(self.half, "ps")
                early = int(self.dut.uo_out.value) & 1
                self._drive(0, 1, bit)
                await Timer(self.half, "ps")
                got = got << 1 | (int(self.dut.uo_out.value) & 1 if self.late else early)
            reply.append(got)
        self._drive(0, 0, 0)
        await Timer(self.half, "ps")
        self._drive(1, 0, 0)
        await Timer(2 * self.half, "ps")
        return reply

    async def configure(self, config):
        for m in cm.set_registers(config.writes()):
            await self.message(m)
        assert await self.message(cm.status()) == QUIET, "setting up left junk in a FIFO"

    async def read(self, lane, count):
        return (await self.message(cm.read(lane, count)))[1:]


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
    dut.ena.value = 1
    dut.ui_in.value = 1
    DRIVEN.update(oe=0, out=0, inputs=0x1F)
    dut.ext_oe.value = 0
    dut.ext_in.value = 0x1F
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 8)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)


# What all partners drive now. Kept here, as several may change it in the same instant.
DRIVEN = dict(oe=0, out=0, inputs=0x1F)


def partner(dut, pin, value):
    """What the chip outside does with a pin: 0, 1 or None to let go.
    Takes effect a moment later: wait before changing another pin."""
    bit = 1 << pin
    DRIVEN["oe"] = DRIVEN["oe"] | bit if value is not None else DRIVEN["oe"] & ~bit
    DRIVEN["out"] = DRIVEN["out"] | bit if value else DRIVEN["out"] & ~bit
    dut.ext_oe.value = DRIVEN["oe"]
    dut.ext_out.value = DRIVEN["out"]


def drive_in(dut, i, bit):
    """The same for IN i, which is always driven."""
    DRIVEN["inputs"] = DRIVEN["inputs"] | 1 << i if bit else DRIVEN["inputs"] & ~(1 << i)
    dut.ext_in.value = DRIVEN["inputs"]


def drive(dut, wire, bit):
    """Either kind, by name: "p2" or "in1"."""
    if wire.startswith("in"):
        drive_in(dut, int(wire[2:]), bit)
    else:
        partner(dut, int(wire[1:]), bit)


# ---- partner chips ----

async def spi_sensor(dut, reply, heard, wires=("p0", "p1", "in1", "p2")):
    """SCK, MOSI, MISO, CS. One transfer."""
    sck, mosi, cs = (getattr(dut, wires[i]) for i in (0, 1, 3))
    miso = wires[2]
    out = [b >> i & 1 for b in reply for i in range(7, -1, -1)] + [0]
    bits = []
    await FallingEdge(cs)
    drive(dut, miso, out[0])
    while True:
        await First(RisingEdge(sck), RisingEdge(cs))
        if int(cs.value):
            break
        bits.append(int(mosi.value))
        await FallingEdge(sck)
        await Timer(15, "ns")
        drive(dut, miso, out[len(bits)])
    drive(dut, miso, None)
    assert len(bits) % 8 == 0, f"CS rose after {len(bits)} bits"
    heard += [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


async def i2c_sensor(dut, address, heard, wires=("p4", "p5")):
    """SCL, SDA. One write, up to and including the stop."""
    scl, sda = (getattr(dut, w) for w in wires)
    while True:
        await FallingEdge(sda)
        if int(scl.value):
            break
    while True:
        byte = 0
        for _ in range(8):
            await RisingEdge(scl)
            byte = byte << 1 | int(sda.value)
            if await First(FallingEdge(scl), stop := RisingEdge(sda)) is stop:
                return
        heard.append(byte)
        if heard[0] == address << 1:
            await Timer(400, "ns")
            drive(dut, wires[1], 0)
        await RisingEdge(scl)
        await FallingEdge(scl)
        await Timer(100, "ns")
        drive(dut, wires[1], None)


async def i2c_sensor_read(dut, address, data, answers):
    """One read. answers: SDA on each 9th clock the chip owns (0 more, 1 enough)."""
    while True:
        await FallingEdge(dut.p5)
        if int(dut.p4.value):
            break
    byte = 0
    for _ in range(8):
        await RisingEdge(dut.p4)
        byte = byte << 1 | int(dut.p5.value)
    await FallingEdge(dut.p4)
    assert byte == address << 1 | 1
    await Timer(400, "ns")
    partner(dut, 5, 0)
    await FallingEdge(dut.p4)
    for byte in data:
        for i in range(7, -1, -1):
            await Timer(400, "ns")
            partner(dut, 5, None if byte >> i & 1 else 0)
            await FallingEdge(dut.p4)
        await Timer(400, "ns")
        partner(dut, 5, None)
        await RisingEdge(dut.p4)
        answers.append(int(dut.p5.value))
        if answers[-1]:
            break
        await FallingEdge(dut.p4)
    await RisingEdge(dut.p5)
    assert int(dut.p4.value) == 1, "no stop"


async def uart_listener(dut, heard, wire="p3"):
    wire = getattr(dut, wire)
    await FallingEdge(wire)
    await Timer(BIT_PS // 2, "ps")
    assert int(wire.value) == 0, "bad start bit"
    byte = 0
    for i in range(8):
        await Timer(BIT_PS, "ps")
        byte |= int(wire.value) << i
    await Timer(BIT_PS, "ps")
    assert int(wire.value) == 1, "bad stop bit"
    heard.append(byte)


async def uart_talker(dut, data, wire="in0"):
    for byte in data:
        for bit in [0] + [byte >> i & 1 for i in range(8)] + [1]:
            drive(dut, wire, bit)
            await Timer(BIT_PS * 98 // 100, "ps")  # 2% fast


async def led_strip(dut, count, heard, wire="p0"):
    wire = getattr(dut, wire)
    for _ in range(count):
        byte = 0
        for _ in range(8):
            await RisingEdge(wire)
            await Timer(525, "ns")  # between a 0 (350 ns high) and a 1 (700 ns)
            byte = byte << 1 | int(wire.value)
        heard.append(byte)


async def audio_chip(dut, count, words, wires=("p0", "p1", "p2")):
    """SCK, SD, WS."""
    sck, sd, ws = (getattr(dut, w) for w in wires)
    bits, side = [], 0
    while len(words) < count:
        await RisingEdge(sck)
        bits.append(int(sd.value))
        if int(ws.value) != side:  # the last bit of a word comes with the change
            assert len(bits) == 16, f"word of {len(bits)} bits"
            words.append((side, int("".join(map(str, bits)), 2)))
            bits, side = [], side ^ 1


async def spi_controller(dut, sent, got, wires=("p0", "p1", "p2", "in0")):
    """SCK, MOSI, MISO, CS. One transfer at 4 MHz."""
    sck, mosi, miso, cs = wires
    drive(dut, cs, 0)
    await Timer(200, "ns")
    for byte in sent:
        value = 0
        for i in range(7, -1, -1):
            drive(dut, mosi, byte >> i & 1)
            await Timer(125_300, "ps")
            value = value << 1 | int(getattr(dut, miso).value)
            drive(dut, sck, 1)
            await Timer(125_300, "ps")
            drive(dut, sck, 0)
            await Timer(1, "ns")
        got.append(value)
    await Timer(125_300, "ps")
    drive(dut, cs, 1)
    await Timer(200, "ns")


async def keyboard(dut, data, wires):
    """PS/2 at 16 kHz: CLK, DATA."""
    clk, line = wires
    for byte in data:
        for bit in [0] + [byte >> i & 1 for i in range(8)] + [1 ^ byte.bit_count() & 1, 1]:
            drive(dut, line, bit)
            await Timer(15, "us")
            drive(dut, clk, 0)
            await Timer(30, "us")
            drive(dut, clk, 1)
            await Timer(15, "us")


async def lights(dut, count, heard, wire):
    """DMX512: a break, a mark, then count bytes."""
    wire = getattr(dut, wire)
    now = lambda: cocotb.utils.get_sim_time("ns")  # noqa: E731
    await FallingEdge(wire)
    start = now()
    await RisingEdge(wire)
    assert now() - start >= 92_000, "break too short"
    start = now()
    for _ in range(count):
        await FallingEdge(wire)
        assert heard or now() - start >= 12_000, "mark after the break too short"
        await Timer(2, "us")
        bits = []
        for _ in range(11):
            bits.append(int(wire.value))
            await Timer(4 if len(bits) < 11 else 0.001, "us")
        assert bits[0] == 0 and bits[9:] == [1, 1], bits
        heard.append(sum(b << i for i, b in enumerate(bits[1:9])))


async def infrared(dut, heard, wire, t_ps):
    """NEC: the gaps between the starts of the 34 flashes of a frame, in units of T."""
    wire = getattr(dut, wire)
    starts, last = [], None
    while len(starts) < 34:
        await RisingEdge(wire)
        now = cocotb.utils.get_sim_time("ps")
        if last is None or now - last > t_ps // 2:
            starts.append(now)
        last = now
    gaps = [round((b - a) / t_ps) for a, b in zip(starts, starts[1:])]
    assert gaps[0] == 24 and set(gaps[1:]) <= {2, 4}, gaps
    bits = [g == 4 for g in gaps[1:]]
    heard += [sum(b << i for i, b in enumerate(bits[n:n + 8])) for n in range(0, 32, 8)]


# ---- tests ----

@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_reset_lets_go_of_every_pin(dut):
    await reset(dut)
    assert int(dut.uio_oe.value) == 0
    host = Host(dut)
    await host.configure(THREE_PROTOCOLS)
    assert int(dut.uio_oe.value) & 0b1111 == 0b1111
    dut.rst_n.value = 0
    await Timer(1, "ps")
    assert int(dut.uio_oe.value) == 0, "reset must not wait for a clock"


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_host_port(dut):
    """FIFO flags, clears, and a message cut short."""
    await reset(dut)
    host = Host(dut)
    assert await host.message(cm.status()) == QUIET
    await host.message(cm.push(1, range(7)))
    await host.message(cm.push(5, range(8)))
    assert await host.message(cm.status()) == [0x00, 0b011101, 0b100000, 0, 0]
    await host.message(cm.push(1, [7, 8, 9]))  # one fits, two are refused
    assert await host.message(cm.status()) == [0x00, 0b011101, 0b100010, 0, 0]
    await host.message(cm.push(3, [1]))
    await host.message(cm.clear_tx(1, 5))
    others = [0x00, 0b110111, 0, 0, 0]
    assert await host.message(cm.status()) == others
    assert await host.read(2, 2) == [0, 0]  # nothing there

    # CS rising in the middle of a byte drops that byte only.
    dut.ui_in.value = 0
    for _ in range(5):
        await Timer(host.half, "ps")
        dut.ui_in.value = 0b110
        await Timer(host.half, "ps")
        dut.ui_in.value = 0b100
    dut.ui_in.value = 1
    await Timer(500, "ns")
    assert await host.message(cm.status()) == others
    await host.message(cm.clear_tx(3))

    # SHR 4 saves a byte (all ones after reset) on every tick of a counter, until bytes get lost.
    c = cm.Config()
    c.shr(4, push="cnt12")
    c.cnt(12, period=9, en=1)
    for m in cm.set_registers(c.writes()):
        await host.message(m)
    await Timer(3, "us")
    assert await host.message(cm.status()) == [0b10010000, 0x3F, 0, 0b010000, 0b010000]
    for m in cm.set_registers([(cm.RUN, 0)]):
        await host.message(m)
    assert await host.read(4, 2) == [0xFF, 0xFF]  # the FIFOs work on while the block stands still
    assert await host.message(cm.status()) == [0b10010000, 0x3F, 0, 0, 0b010000]
    await host.message(cm.clear_rx(0, 1, 2, 3, 5))
    assert await host.message(cm.status()) == [0b10010000, 0x3F, 0, 0, 0b010000]
    await host.message(cm.clear_rx(4))
    assert await host.message(cm.status()) == QUIET


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_three_protocols_at_once(dut):
    """SPI, I2C and UART both ways, set up and used only through the host port."""
    await reset(dut)
    rng = random.Random(1)
    host = Host(dut)
    await host.configure(THREE_PROTOCOLS)

    for n in (1, 4, 8):
        spi_out, spi_back = rng.randbytes(n), rng.randbytes(n)
        i2c_out = [0x48 << 1, *rng.randbytes(2)]
        uart_out, uart_back = rng.randrange(256), list(rng.randbytes(2))
        spi_heard, i2c_heard, uart_heard = [], [], []
        partners = [cocotb.start_soon(t) for t in (
            spi_sensor(dut, spi_back, spi_heard), i2c_sensor(dut, 0x48, i2c_heard),
            uart_listener(dut, uart_heard), uart_talker(dut, uart_back))]

        await host.message(cm.push(0, spi_out))
        await host.message(cm.push(2, i2c_out))
        await host.message(cm.push(3, [uart_out]))
        await host.message(cm.go(0, 2, 3))
        for p in partners:
            await p
        await Timer(2, "us")

        assert spi_heard == list(spi_out)
        assert i2c_heard == i2c_out
        assert uart_heard == [uart_out]
        flags = (await host.message(cm.status()))[0]
        assert flags == 0b0111, f"bytes should wait in RX FIFOs 0, 1 and 2, flags {flags:08b}"
        assert await host.read(2, 3) == i2c_out  # what was on the wire
        assert await host.read(0, n) == list(spi_back)
        assert await host.read(1, 2) == uart_back
        assert await host.message(cm.status()) == QUIET


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_byte_arriving_during_a_read_is_kept(dut):
    await reset(dut)
    host = Host(dut)
    await host.configure(THREE_PROTOCOLS)
    sent = [0xA7, 0x3C, 0x91]
    talker = cocotb.start_soon(uart_talker(dut, sent))
    host.half = 1_700_000  # slow, so each byte lands somewhere inside a read
    got = await host.read(1, 12)
    await talker
    assert [b for b in got if b] == sent, got


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_i2c_read(dut):
    await reset(dut)
    rng = random.Random(2)
    host = Host(dut)
    await host.configure(THREE_PROTOCOLS)
    for n in (1, 2, 5):
        data, answers = list(rng.randbytes(n)), []
        sensor = cocotb.start_soon(i2c_sensor_read(dut, 0x48, data, answers))
        await host.message(cm.push(2, [0x48 << 1 | 1] + [0xFF] * n))
        await host.message(cm.go(2))
        await sensor
        await Timer(2, "us")
        assert answers == [0] * (n - 1) + [1]
        assert await host.read(2, n + 1) == [0x91, *data]
        assert await host.message(cm.status()) == QUIET


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_ws2812_strip(dut):
    """Ten LEDs, so the host has to refill the FIFO while the frame goes out."""
    await reset(dut)
    host = Host(dut)
    await host.configure(WS2812)
    colours = list(random.Random(3).randbytes(30))
    heard = []

    listener = cocotb.start_soon(led_strip(dut, len(colours), heard))
    await host.message(cm.push(0, colours[:8]))
    await host.message(cm.go(0))
    left = colours[8:]
    while left:
        if not (await host.message(cm.status()))[2] & 1:  # lane 0 not full
            await host.message(cm.push(0, [left.pop(0)]))
    await listener
    assert heard == colours
    await Timer(60, "us")
    assert int(dut.p0.value) == 0
    assert await host.message(cm.status()) == QUIET


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_spi_target(dut):
    """Somebody else's SPI controller, 4 MHz. SCK p0, MOSI p1, MISO p2, CS in0."""
    await reset(dut)
    rng = random.Random(4)
    host = Host(dut)
    partner(dut, 0, 0)
    await host.configure(SPI_TARGET)
    for n in (1, 3, 8):
        sent, reply, got = rng.randbytes(n), rng.randbytes(n), []
        await host.message(cm.push(0, reply))
        assert not int(dut.uio_oe.value) & 0b100, "drives MISO while not selected"
        await spi_controller(dut, sent, got)
        assert got == list(reply)
        assert await host.read(0, n) == list(sent)
        assert await host.message(cm.status()) == QUIET


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_i2s_audio(dut):
    """Six stereo samples, more than the FIFO holds. SCK p0, SD p1, WS p2."""
    await reset(dut)
    host = Host(dut)
    await host.configure(I2S)
    data = list(random.Random(5).randbytes(24))
    words = []

    listener = cocotb.start_soon(audio_chip(dut, len(data) // 2, words))
    await host.message(cm.push(0, data[:8]))
    await host.message(cm.go(0))
    for i in range(8, len(data), 4):  # asking for the flags before each byte would be too slow
        await FallingEdge(dut.p2)  # one more stereo sample has gone out
        await host.message(cm.push(0, data[i:i + 4]))
    await listener
    assert words == [(i & 1, data[2 * i] << 8 | data[2 * i + 1]) for i in range(len(data) // 2)]


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_onewire_read(dut):
    """Reset, presence, two commands and one byte back from a sensor on p0."""
    await reset(dut)
    host = Host(dut)
    await host.configure(ONEWIRE)
    heard = []

    async def sensor():
        await FallingEdge(dut.p0)
        start = cocotb.utils.get_sim_time("us")
        await RisingEdge(dut.p0)
        assert cocotb.utils.get_sim_time("us") - start >= 480
        await Timer(30, "us")
        partner(dut, 0, 0)
        await Timer(100, "us")
        partner(dut, 0, None)
        for _ in range(16):
            await FallingEdge(dut.p0)
            await Timer(30, "us")
            heard.append(int(dut.p0.value))
        for i in range(8):
            await FallingEdge(dut.p0)
            if not 0xA6 >> i & 1:
                partner(dut, 0, 0)
                await Timer(15, "us")
                partner(dut, 0, None)

    cocotb.start_soon(sensor())
    await host.message(cm.push(0, [0xCC, 0xBE, 0xFF]))
    await host.message(cm.go(0))
    await Timer(2900, "us")
    assert heard == [byte >> i & 1 for byte in (0xCC, 0xBE) for i in range(8)]
    assert await host.read(0, 3) == [0xCC, 0xBE, 0xA6]
    assert await host.message(cm.status()) == QUIET


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_uart_spi_bridge(dut):
    """UART in on in0, SPI on p0, p1, in1 and p2, the replies out on p3. The host only sets it up."""
    await reset(dut)
    rng = random.Random(6)
    host = Host(dut)
    await host.configure(BRIDGE)
    sent, replies, heard, back = rng.randbytes(12), rng.randbytes(12), [], []

    async def device():
        for reply in replies:
            await spi_sensor(dut, [reply], heard)

    async def listener():
        for _ in replies:
            await uart_listener(dut, back)

    cocotb.start_soon(device())
    cocotb.start_soon(listener())
    await uart_talker(dut, sent)
    await Timer(15 * BIT_PS, "ps")
    assert heard == list(sent)
    assert back == list(replies)
    assert await host.message(cm.status()) == QUIET


@cocotb.test(timeout_time=8, timeout_unit="ms")
async def test_nothing_is_left_of_the_protocol_before(dut):
    """Another configuration without a reset. The bridge's lane 3 takes bytes from RX FIFO 0, and its pins drive."""
    await reset(dut)
    host = Host(dut)
    await host.configure(BRIDGE)
    await host.configure(PROTOCOLS["spi"])
    heard = []
    device = cocotb.start_soon(spi_sensor(dut, [0x12, 0x34, 0x56], heard))
    await host.message(cm.push(0, [0x9A, 0xBC, 0xDE]))
    await host.message(cm.go(0))
    await device
    await Timer(2, "us")
    assert heard == [0x9A, 0xBC, 0xDE]
    assert await host.read(0, 3) == [0x12, 0x34, 0x56]
    await host.configure(PROTOCOLS["uart_receive"])  # in the same block, and drives nothing
    assert int(dut.uio_oe.value) == 0


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_can_frames(dut):
    """Decode frames on p0 the way a CAN receiver would: destuff, then check the CRC."""
    await reset(dut)
    rng = random.Random(7)
    host = Host(dut)
    await host.configure(CAN)
    host.half = 48_000  # 10 MHz, to keep up with the longest frame. Only for writing: too fast to read back
    bit = 60 * CLK_PS
    for size in (0, 1, 8, 8):
        ident, data = rng.randrange(2048), rng.randbytes(size)
        for m in cm.set_registers(frame_length(size)):
            await host.message(m)
        queue = frame_bytes(ident, data)
        await host.message(cm.push(0, queue[:8]))
        assert int(dut.p0.value) == 1

        async def receive():
            await FallingEdge(dut.p0)
            await Timer(bit // 2, "ps")
            bits, run = [], 0
            while run < 11:  # recessive bits that end a frame
                bits.append(int(dut.p0.value))
                run = run + 1 if bits[-1] else 0
                await Timer(bit, "ps")
            return bits

        task = cocotb.start_soon(receive())
        await host.message(cm.go(0))
        if queue[8:]:
            await Timer(20, "us")
            await host.message(cm.push(0, queue[8:]))
        bits = await task
        got, run, last = [], 0, None
        wanted = len(frame_bits(ident, data)) + 15
        while len(got) < wanted:
            b = bits.pop(0)
            if run == 5:
                assert b != last, "six equal bits"
                run, last = 1, b
                continue
            run, last = run + 1 if b == last else 1, b
            got.append(b)
        if run == 5:
            assert bits.pop(0) != last, "no stuff bit after the CRC"
        assert bits == [1] * len(bits)
        assert "".join(map(str, got[:-15])) == frame_bits(ident, data)
        crc = 0
        for b in got:  # over the CRC too, which must leave nothing
            crc = (crc << 1 & 0x7FFF) ^ (0x4599 if (crc >> 14) ^ b else 0)
        assert crc == 0
        await Timer(3 * bit, "ps")
    assert await host.message(cm.status()) == QUIET


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_can_send_and_listen(dut):
    """Our sender (p0) and our listener (p4) on one bus, with another node that also
    sends, and acknowledges what we send. The listener must hear both."""
    await reset(dut)
    rng = random.Random(8)
    host = Host(dut)  # reading is not reliable much faster than this, see host_port.sv
    both = copy.deepcopy(CAN)
    can_listen_config.add(both)
    other = 1

    async def bus():
        while True:
            await ClockCycles(dut.clk, 1)
            partner(dut, 4, int(dut.p0.value) & other)

    partner(dut, 4, 1)
    await host.configure(both)
    cocotb.start_soon(bus())
    bit = 60 * CLK_PS
    await Timer(12 * bit, "ps")

    async def drain(until):
        """Read RX FIFO 2 while the frame comes in."""
        got = []
        while cocotb.utils.get_sim_time("ps") < until:
            reply = await host.message(cm.read(2, 0))  # nothing but "is a byte waiting?"
            if reply[0] & 0b0100:
                got += await host.read(2, 1)
        return got

    def stuffed(ident, data):
        bits = [int(b) for b in frame_bits(ident, data)]
        crc = 0
        for b in bits:
            crc = (crc << 1 & 0x7FFF) ^ (0x4599 if (crc >> 14) ^ b else 0)
        wire, run, last = [], 0, None
        for b in bits + [crc >> i & 1 for i in range(14, -1, -1)]:
            wire.append(b)
            run, last = run + 1 if b == last else 1, b
            if run == 5:
                wire.append(1 - b)
                run, last = 1, 1 - b
        return wire

    for size, ours in ((2, True), (8, False), (0, True), (5, True), (3, False), (8, True)):
        ident, data = rng.randrange(2048), rng.randbytes(size)
        wire = stuffed(ident, data)
        if ours:
            for m in cm.set_registers(frame_length(size)):
                await host.message(m)
            queue = frame_bytes(ident, data)
            await host.message(cm.push(0, queue[:8]))

        async def neighbour():
            nonlocal other
            if ours:  # acknowledge: one low bit after the CRC and its delimiter
                await FallingEdge(dut.p0)
                await Timer((len(wire) + 1) * bit, "ps")
                other = 0
                await Timer(bit, "ps")
            else:
                for b in wire:
                    other = b
                    await Timer(bit, "ps")
            other = 1

        cocotb.start_soon(neighbour())
        if ours:
            await host.message(cm.go(0))
            if queue[8:]:  # more than the FIFO holds: top it up while bytes come back
                await Timer(20, "us")
                await host.message(cm.push(0, queue[8:]))
        got = await drain(cocotb.utils.get_sim_time("ps") + (len(wire) + 16) * bit)
        assert can_listen_config.parse(got) == (ident, data, len(got))
        assert can_listen_config.parse(got[:-1]) is None
        try:
            can_listen_config.parse(got[:2] + [got[2] ^ 0x80] + got[3:])
        except ValueError:
            pass
        else:
            raise AssertionError("parse() took a damaged frame")
    assert await host.message(cm.status()) == QUIET


# ---- four different protocols at once, wherever place() puts them ----

class Four:
    """Sets the chip up and finds each protocol's wires and lane."""

    def __init__(self, dut, *names):
        self.dut, self.names = dut, names
        self.chip, self.where = place({n: PROTOCOLS[n] for n in names})
        for n in names:
            dut._log.info(f"{n}: {dict(sorted(self.where[n].items()))}")

    def wires(self, name, *pins):
        """The testbench wires that carry these pins of the protocol's own settings file."""
        units = [self.where[name][f"pin{p}" if isinstance(p, int) else p] for p in pins]
        return [re.sub("^pin", "p", u) for u in units]

    def lane(self, name):
        return next(int(new[3:]) for old, new in self.where[name].items() if old.startswith("shr"))

    async def start(self):
        await reset(self.dut)
        self.host = Host(self.dut)
        await self.host.configure(self.chip)

    async def push(self, name, data):
        await self.host.message(cm.push(self.lane(name), data))

    async def go(self, *names):
        await self.host.message(cm.go(*(self.lane(n) for n in names)))

    async def read(self, name, count):
        return await self.host.read(self.lane(name), count)

    async def finish(self, partners):
        for p in partners:
            await with_timeout(p, 8, "ms")

    async def nothing_left(self):
        assert await self.host.message(cm.status()) == QUIET, "bytes left behind"


@cocotb.test(timeout_time=12, timeout_unit="ms")
async def test_four_spi_ws2812_i2c_ps2(dut):
    rng = random.Random(9)
    four = Four(dut, "spi", "ws2812", "i2c", "ps2")
    await four.start()
    await Timer(210, "us")  # PS/2 needs one quiet moment to know where bytes start
    for _ in range(2):
        spi_out, spi_back, colours, keys = (list(rng.randbytes(n)) for n in (8, 8, 6, 3))
        i2c_out = [0x48 << 1, *rng.randbytes(3)]
        spi_heard, strip_heard, i2c_heard = [], [], []
        partners = [cocotb.start_soon(t) for t in (
            keyboard(dut, keys, four.wires("ps2", 4, 5)),
            spi_sensor(dut, spi_back, spi_heard, four.wires("spi", 0, 1, "in1", 2)),
            led_strip(dut, 6, strip_heard, *four.wires("ws2812", 0)),
            i2c_sensor(dut, 0x48, i2c_heard, four.wires("i2c", 4, 5)))]
        await Timer(100, "us")  # the keyboard is in the middle of a byte
        await four.push("spi", spi_out)
        await four.push("ws2812", colours)
        await four.push("i2c", i2c_out)
        await four.go("spi", "ws2812", "i2c")
        await four.finish(partners)
        await Timer(5, "us")
        assert spi_heard == spi_out and strip_heard == colours and i2c_heard == i2c_out
        assert await four.read("spi", 8) == spi_back
        assert await four.read("i2c", 4) == i2c_out
        got = await four.read("ps2", 6)
        assert [ps2_config.check(*got[i:i + 2]) for i in range(0, 6, 2)] == keys
        await four.nothing_left()


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_four_can_both_ways_uart_i2s(dut):
    """CAN sends to our own CAN listener, next to a UART and an audio stream."""
    rng = random.Random(10)
    four = Four(dut, "can", "can_listen", "uart_send", "i2s")
    await four.start()
    tx, (rx,) = getattr(dut, four.wires("can", 0)[0]), four.wires("can_listen", 4)

    async def bus():
        while True:
            await ClockCycles(dut.clk, 1)
            drive(dut, rx, int(tx.value))

    cocotb.start_soon(bus())
    await Timer(12, "us")
    for size in (2, 0, 1):
        ident, data = rng.randrange(2048), rng.randbytes(size)
        letter, audio, heard, words = rng.randrange(256), rng.randbytes(8), [], []
        for m in cm.set_registers(frame_length(size, int(four.where["can"]["cnt2"][3:]))):
            await four.host.message(m)
        partners = [cocotb.start_soon(t) for t in (
            uart_listener(dut, heard, *four.wires("uart_send", 3)),
            audio_chip(dut, 4, words, four.wires("i2s", 0, 1, 2)))]
        await four.push("can", frame_bytes(ident, data))
        await four.push("uart_send", [letter])
        await four.push("i2s", audio)
        await four.go("can", "uart_send", "i2s")
        await four.finish(partners)
        await Timer(70, "us")
        got = await four.read("can_listen", 5 + size)
        assert can_listen_config.parse(got) == (ident, data, 5 + size)
        assert heard == [letter]
        assert words == [(i & 1, audio[2 * i] << 8 | audio[2 * i + 1]) for i in range(4)]
        await four.nothing_left()


@cocotb.test(timeout_time=12, timeout_unit="ms")
async def test_four_dmx_nec_spi_target_uart_receive(dut):
    """The infrared runs 112 times too fast here; nec_tb.sv checks its real timing."""
    rng = random.Random(11)
    four = Four(dut, "dmx", "nec", "spi_target", "uart_receive")
    T = 300
    for old, period in ((0, T - 1), (3, 10)):  # T and the light's own frequency
        a = cm.address("cnt", int(four.where["nec"][f"cnt{old}"][3:]))
        four.chip.regs[a], four.chip.regs[a + 1] = period & 0xFF, period >> 8
    sck, cs = four.wires("spi_target", 0, "in0")
    await four.start()
    drive(dut, sck, 0)
    await Timer(1, "us")
    for _ in range(2):
        levels, letters, sent, reply = (list(rng.randbytes(n)) for n in (5, 4, 8, 8))
        address, command = rng.randbytes(2)
        remote = [address, 255 - address, command, 255 - command]
        lit, seen, got = [], [], []
        await four.push("nec", remote)
        await four.push("spi_target", reply)
        partners = [cocotb.start_soon(t) for t in (
            lights(dut, 6, lit, *four.wires("dmx", 0)),
            infrared(dut, seen, *four.wires("nec", 0), T * CLK_PS),
            uart_talker(dut, letters, *four.wires("uart_receive", "in0")))]
        await four.go("dmx", "nec")
        await four.push("dmx", [0] + levels)
        partners.append(cocotb.start_soon(spi_controller(dut, sent, got, four.wires("spi_target", 0, 1, 2, "in0"))))
        await four.finish(partners)
        await Timer(50, "us")
        assert lit == [0] + levels and seen == remote and got == reply
        assert await four.read("spi_target", 8) == sent
        assert await four.read("uart_receive", 4) == letters
        await four.nothing_left()


@cocotb.test(timeout_time=12, timeout_unit="ms")
async def test_four_with_an_fsm_each(dut):
    """WS2812, DMX, NEC (again 112 times too fast) and I2C."""
    rng = random.Random(12)
    four = Four(dut, "ws2812", "dmx", "nec", "i2c")
    T = 300
    for old, period in ((0, T - 1), (3, 10)):
        a = cm.address("cnt", int(four.where["nec"][f"cnt{old}"][3:]))
        four.chip.regs[a], four.chip.regs[a + 1] = period & 0xFF, period >> 8
    await four.start()
    for _ in range(2):
        colours, levels = list(rng.randbytes(6)), list(rng.randbytes(5))
        i2c_out = [0x48 << 1, *rng.randbytes(3)]
        address, command = rng.randbytes(2)
        remote = [address, 255 - address, command, 255 - command]
        strip, lit, seen, i2c_heard = [], [], [], []
        await four.push("ws2812", colours)
        await four.push("nec", remote)
        await four.push("i2c", i2c_out)
        partners = [cocotb.start_soon(t) for t in (
            led_strip(dut, 6, strip, *four.wires("ws2812", 0)),
            lights(dut, 6, lit, *four.wires("dmx", 0)),
            infrared(dut, seen, *four.wires("nec", 0), T * CLK_PS),
            i2c_sensor(dut, 0x48, i2c_heard, four.wires("i2c", 4, 5)))]
        await four.go("ws2812", "dmx", "nec", "i2c")
        await four.push("dmx", [0] + levels)
        await four.finish(partners)
        await Timer(50, "us")
        assert strip == colours and lit == [0] + levels and seen == remote and i2c_heard == i2c_out
        assert await four.read("i2c", 4) == i2c_out
        await four.nothing_left()


@cocotb.test(timeout_time=12, timeout_unit="ms")
async def test_five_at_once(dut):
    rng = random.Random(13)
    five = Four(dut, "i2c", "ps2", "uart_send", "ws2812", "spi")
    await five.start()
    await Timer(210, "us")  # for PS/2
    for _ in range(2):
        spi_out, spi_back, colours, keys, letters = (list(rng.randbytes(n)) for n in (8, 8, 6, 3, 1))
        i2c_out = [0x48 << 1, *rng.randbytes(3)]
        spi_heard, strip_heard, i2c_heard, uart_heard = [], [], [], []
        partners = [cocotb.start_soon(t) for t in (
            keyboard(dut, keys, five.wires("ps2", 4, 5)),
            spi_sensor(dut, spi_back, spi_heard, five.wires("spi", 0, 1, "in1", 2)),
            led_strip(dut, 6, strip_heard, *five.wires("ws2812", 0)),
            uart_listener(dut, uart_heard, *five.wires("uart_send", 3)),
            i2c_sensor(dut, 0x48, i2c_heard, five.wires("i2c", 4, 5)))]
        await Timer(100, "us")  # the keyboard is in the middle of a byte
        for name, data in (("spi", spi_out), ("ws2812", colours), ("i2c", i2c_out), ("uart_send", letters)):
            await five.push(name, data)
        await five.go("spi", "ws2812", "i2c", "uart_send")
        await five.finish(partners)
        await Timer(5, "us")
        assert spi_heard == spi_out and strip_heard == colours and i2c_heard == i2c_out and uart_heard == letters
        assert await five.read("spi", 8) == spi_back
        assert await five.read("i2c", 4) == i2c_out
        got = await five.read("ps2", 6)
        assert [ps2_config.check(*got[i:i + 2]) for i in range(0, 6, 2)] == keys
        await five.nothing_left()


@cocotb.test(timeout_time=6, timeout_unit="ms")
async def test_uart_listener_keeps_only_its_bytes(dut):
    """The SHR's comparator: of the bytes on the wire, only those whose upper half is 5 reach the host."""
    await reset(dut)
    host = Host(dut)
    await host.configure(match_config.c)
    data = [0x5A, 0xA5, 0x53, 0x4F, 0x50, 0xF5, 0x05, 0x5F]
    for byte in data:
        await uart_talker(dut, [byte])
        assert int(dut.p1.value) == (byte >> 4 == 5), f"the FSM is wrong about {byte:#x}"
    mine = [b for b in data if b >> 4 == 5]
    assert await host.read(1, len(mine)) == mine
    assert await host.message(cm.status()) == QUIET, "another byte was kept"


# ---- a debugger, a motor, a card reader and scales ----

async def jtag_chip(dut, idcode, wires):
    """A TAP with a 4-bit instruction register: IDCODE (after reset) and BYPASS (all ones)."""
    tck, tdi, tdo, tms = (getattr(dut, wires[0]), getattr(dut, wires[1]), wires[2], getattr(dut, wires[3]))
    step = {  # state: next for TMS 0, for TMS 1
        "reset": ("idle", "reset"), "idle": ("idle", "select dr"),
        "select dr": ("capture dr", "select ir"), "capture dr": ("shift dr", "exit1 dr"),
        "shift dr": ("shift dr", "exit1 dr"), "exit1 dr": ("pause dr", "update dr"),
        "pause dr": ("pause dr", "exit2 dr"), "exit2 dr": ("shift dr", "update dr"),
        "update dr": ("idle", "select dr"),
        "select ir": ("capture ir", "reset"), "capture ir": ("shift ir", "exit1 ir"),
        "shift ir": ("shift ir", "exit1 ir"), "exit1 ir": ("pause ir", "update ir"),
        "pause ir": ("pause ir", "exit2 ir"), "exit2 ir": ("shift ir", "update ir"),
        "update ir": ("idle", "select dr")}
    state, bypass, reg, length = "pause dr", True, 0, 1
    while True:
        await RisingEdge(tck)
        if state == "capture dr":
            reg, length = (0, 1) if bypass else (idcode, 32)
        elif state == "capture ir":
            reg, length = 1, 4
        elif state in ("shift dr", "shift ir"):
            reg = reg >> 1 | int(tdi.value) << (length - 1)
        state = step[state][int(tms.value)]
        if state == "reset":
            bypass = False
        elif state == "update ir":
            bypass = reg == 15
        await FallingEdge(tck)
        await Timer(20, "ns")
        drive(dut, tdo, reg & 1 if state in ("shift dr", "shift ir") else 1)


async def scales(dut, value, wires):
    sck, data = getattr(dut, wires[0]), wires[1]
    drive(dut, data, 0)
    for i in range(25):
        await RisingEdge(sck)
        await Timer(100, "ns")
        drive(dut, data, value >> (23 - i) & 1 if i < 24 else 1)


async def card_reader(dut, number, bits, wires):
    for i in range(bits - 1, -1, -1):
        wire = wires[number >> i & 1]
        drive(dut, wire, 0)
        await Timer(20, "us")
        drive(dut, wire, 1)
        await Timer(80, "us")


async def motor_controller(dut, frames, wire):
    line = getattr(dut, wire)
    while True:
        bits = 0
        for _ in range(16):
            await RisingEdge(line)
            start = cocotb.utils.get_sim_time("ns")
            await FallingEdge(line)
            bits = bits << 1 | (cocotb.utils.get_sim_time("ns") - start > 900)
        frames.append([bits >> 8, bits & 0xFF])


@cocotb.test(timeout_time=15, timeout_unit="ms")
async def test_jtag_dshot_wiegand_hx711(dut):
    four = Four(dut, "jtag", "wiegand", "hx711", "dshot")
    await four.start()
    # The two JTAG queues are the lanes of its two SHRs.
    tdi, tms = (int(four.where["jtag"][s][3:]) for s in ("shr0", "shr1"))
    wires = four.wires("jtag", 0, 1, "in1", 2)
    sensor, reader, motor = four.wires("hx711", 0, 1), four.wires("wiegand", 4, 5), four.wires("dshot", 0)[0]
    for w in (sensor[1], *reader):
        drive(dut, w, 1)
        await Timer(100, "ns")
    idcode, number, weight, frames = 0x4BA00477, 0x2F6C0E5, -123456, []
    cocotb.start_soon(jtag_chip(dut, idcode, wires))
    cocotb.start_soon(motor_controller(dut, frames, motor))
    card = cocotb.start_soon(card_reader(dut, number, 26, reader))
    scale = cocotb.start_soon(scales(dut, weight & 0xFFFFFF, sensor))

    async def scan(*args, **kwargs):
        a, b, start = jtag_config.scan(*args, **kwargs)
        await four.host.message(cm.push(tms, a))
        await four.host.message(cm.push(tdi, b))
        await four.host.message(cm.go(tdi))
        await Timer(1700 * len(a), "ns")
        return jtag_config.answer(await four.host.read(tdi, len(a)), start, args[0])

    assert await scan(32, reset=True) == idcode
    await four.push("dshot", dshot_config.frame(1046))
    await four.go("hx711", "dshot")
    assert await scan(4, 0b1111, instruction=True) == 0b0001  # every chip answers ...01
    assert await scan(33, 0x12345678) == 0x12345678 << 1      # BYPASS: one clock late
    await four.push("dshot", dshot_config.frame(0))
    await four.go("dshot")
    await scale
    await card
    await Timer(5100, "us")
    assert frames == [dshot_config.frame(1046), dshot_config.frame(0)]
    assert hx711_config.parse(await four.read("hx711", 3)) == weight
    assert wiegand_config.parse(await four.read("wiegand", 4)) == number
    await four.nothing_left()


# ---- Ethernet out and an I2C target, with a fast host ----

async def ethernet_bytes(dut, wires, count):
    """Bits from the level in the second half of each, timed from the first edge."""
    p, n = (getattr(dut, w) for w in wires)
    await RisingEdge(n)  # the first bit is a 1: low, then high
    await Timer(75, "ns")
    data = []  # 6 clocks to a bit
    for _ in range(count):
        byte = 0
        for i in range(8):
            assert int(p.value) != int(n.value), f"no signal in bit {i} of byte {len(data)}"
            byte |= int(p.value) << i
            await Timer(6 * CLK_PS, "ps")
        data.append(byte)
    return data


async def i2c_write(dut, address, data, wires):
    """A 400 kHz controller. True if every byte was acknowledged."""
    scl, sda = wires

    async def bit(level):
        await Timer(500, "ns")
        drive(dut, sda, None if level else 0)
        await Timer(800, "ns")
        drive(dut, scl, 1)
        await Timer(600, "ns")
        seen = int(getattr(dut, sda).value)
        drive(dut, scl, 0)
        await Timer(100, "ns")
        return seen

    drive(dut, sda, 0)
    await Timer(700, "ns")
    drive(dut, scl, 0)
    answers = []
    for byte in (address << 1, *data):
        for i in range(7, -1, -1):
            await bit(byte >> i & 1)
        answers.append(await bit(1))
    await Timer(500, "ns")
    drive(dut, sda, 0)
    await Timer(700, "ns")
    drive(dut, scl, 1)
    await Timer(700, "ns")
    drive(dut, sda, None)
    return not any(answers)


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_ethernet_i2c_target(dut):
    """The host has to push at 10 Mbit/s here, no faster and no slower: a 10 MHz SPI clock."""
    four = Four(dut, "ethernet", "i2c_target")
    await four.start()
    four.host.half = 50_010  # 0.02% slow, as real clocks may be
    scl, sda = four.wires("i2c_target", 1, 2)
    drive(dut, scl, 1)
    rng = random.Random(11)
    for size in (46, 1500):
        frame = ethernet_config.frame([0xFF] * 6, [2, 0, 0, 0, 0, 1], 0x0800, rng.randbytes(size))
        told = list(rng.randbytes(7))
        heard = cocotb.start_soon(ethernet_bytes(dut, four.wires("ethernet", 0, 1), len(frame)))
        writer = cocotb.start_soon(i2c_write(dut, 0x42, told, (scl, sda)))
        await four.push("ethernet", frame[:8])
        await four.go("ethernet")
        await four.push("ethernet", frame[8:])
        assert await heard == frame
        assert await writer, "not acknowledged"
        assert await four.read("i2c_target", 7) == told
        await Timer(10, "us")
    await four.nothing_left()


async def ethernet_sender(dut, wire, data, bit_ps):
    """RD-, the inverse of the line: each bit is itself, then its inverse. Low for 300 ns ends it."""
    for byte in data:
        for i in range(8):
            drive(dut, wire, byte >> i & 1)
            await Timer(bit_ps // 2, "ps")
            drive(dut, wire, 1 ^ byte >> i & 1)
            await Timer(bit_ps - bit_ps // 2, "ps")
    drive(dut, wire, 0)
    await Timer(300, "ns")
    drive(dut, wire, 1)


@cocotb.test(timeout_time=8, timeout_unit="ms")
async def test_ethernet_both_ways(dut):
    """A station: it receives a frame, then sends one and hears its own start."""
    four = Four(dut, "ethernet", "ethernet_rx")
    await four.start()
    lane, (rd,) = four.lane("ethernet_rx"), four.wires("ethernet_rx", "in0")
    four.host.late = True
    rng = random.Random(12)
    for size, half, bit in ((46, 50_000, 100_010), (1500, 50_010, 99_990)):  # clocks 0.01% and 0.03% apart
        four.host.half = half
        frame = ethernet_config.frame([2, 0, 0, 0, 0, 2], [2, 0, 0, 0, 0, 1], 0x0800, rng.randbytes(size))
        sender = cocotb.start_soon(ethernet_sender(dut, rd, frame, bit))
        while not (await four.host.message([7 << 5]))[0] >> lane & 1:  # is a byte waiting?
            pass
        data = await four.host.read(lane, len(frame))
        assert ethernet_rx_config.body(data) == bytes(frame[8:-4])
        await sender
        await Timer(10, "us")
        await four.nothing_left()

    async def loop():  # what a line receiver gives when RD is wired to TD
        tdp = getattr(dut, four.wires("ethernet", 0)[0])
        while True:
            drive(dut, rd, 1 ^ int(tdp.value))
            await First(RisingEdge(tdp), FallingEdge(tdp))
    cocotb.start_soon(loop())
    four.host.half = 50_010
    frame = ethernet_config.frame([0xFF] * 6, [2, 0, 0, 0, 0, 1], 0x0806, rng.randbytes(46))
    heard = cocotb.start_soon(ethernet_bytes(dut, four.wires("ethernet", 0, 1), len(frame)))
    await four.push("ethernet", frame[:8])
    await four.go("ethernet")
    await four.push("ethernet", frame[8:])
    assert await heard == frame
    await Timer(10, "us")
    assert await four.host.read(lane, 8) == frame[8:16]  # all the FIFO holds: nobody read meanwhile
    assert (await four.host.message(cm.status()))[4] == 1 << lane, "the rest was not counted as lost"
    await four.host.message(cm.clear_rx(lane))
    await four.nothing_left()


# ---- low-speed USB: a host on the wires, and the program of the microcontroller beside the chip ----

USB_BIT = 40 * CLK_PS


class UsbPort:
    """A computer's USB port. D+ is p0 and D- p1; the chip's pull-up on D- is the testbench's."""

    def __init__(self, dut, bit_ps=USB_BIT):
        self.dut, self.bit, self.driving, self.gaps = dut, bit_ps, False, []
        cocotb.start_soon(self._pull_down())

    async def _pull_down(self):
        """The port's resistor: D+ is low while nobody drives it."""
        while True:
            if not self.driving:
                partner(self.dut, 0, None if int(self.dut.uio_oe.value) & 1 else 0)
            await ValueChange(self.dut.uio_oe)

    def _wires(self, plus, minus):
        partner(self.dut, 0, plus)
        partner(self.dut, 1, minus)

    async def _end(self):
        self._wires(0, 0)
        await Timer(2 * self.bit, "ps")
        self._wires(0, 1)
        self.ended = get_sim_time("ps")
        await Timer(self.bit, "ps")
        self.driving = False
        self._wires(None if int(self.dut.uio_oe.value) & 1 else 0, None)

    async def send(self, data):
        """A packet, SYNC to checksum, then the end of packet."""
        self.driving = True
        k, ones = 0, 0
        for byte in data:
            for i in range(8):
                ones = ones + 1 if byte >> i & 1 else 0
                k ^= 1 ^ byte >> i & 1
                self._wires(k, 1 ^ k)
                await Timer(self.bit, "ps")
                if ones == 6:  # a stuffed 0
                    k, ones = 1 ^ k, 0
                    self._wires(k, 1 ^ k)
                    await Timer(self.bit, "ps")
        await self._end()

    async def wait(self, us):
        """A quiet bus: only the end of packet that a port sends every millisecond."""
        while us > 0:
            await Timer(min(us, 1000), "us")
            us -= 1000
            if us > 0:
                self.driving = True
                await self._end()

    async def receive(self):
        """The chip's answer with its SYNC, or None if there is none within 18 bit times.
        Checks when it starts, that both wires always differ, how it ends, and that the chip lets go."""
        plus, minus = self.dut.p0, self.dut.p1
        if await First(fell := FallingEdge(minus), Timer(18 * self.bit, "ps")) is not fell:
            return None
        gap = (get_sim_time("ps") - self.ended) / USB_BIT
        assert 2 <= gap <= 6.5, f"the answer began {gap:.2f} bit times after the end of the packet"
        wire = []
        await Timer(USB_BIT // 2, "ps")
        while int(plus.value) or int(minus.value):
            assert int(plus.value) != int(minus.value), "both wires high"
            wire.append(int(plus.value))
            assert len(wire) < 120, f"no end of packet: {wire}"
            if await First(change := ValueChange(minus), Timer(USB_BIT, "ps")) is change:
                await Timer(USB_BIT // 2, "ps")
        await Timer(USB_BIT, "ps")
        assert not int(plus.value) and not int(minus.value), "the end of packet is shorter than 2 bits"
        await Timer(USB_BIT, "ps")
        assert (int(plus.value), int(minus.value)) == (0, 1), "the end of packet is longer than 2 bits"
        await Timer(USB_BIT, "ps")
        assert not int(self.dut.uio_oe.value) & 3, "the chip still drives the bus"
        self.ended = get_sim_time("ps") - USB_BIT * 3 // 2
        bits, before, ones = [], 0, 0
        for k in wire:
            bit, before = int(k == before), k
            if ones == 6:
                assert not bit, "seven 1s in a row"
                ones = 0
                continue
            bits.append(bit)
            ones = ones + 1 if bit else 0
        assert len(bits) % 8 == 0, f"{len(bits)} bits"
        self.gaps.append((gap, len(bits) > 16))
        return [sum(b << i for i, b in enumerate(bits[n:n + 8])) for n in range(0, len(bits), 8)]

    def log_gaps(self):
        for long, name in ((False, "ACK and NAK"), (True, "queued packets")):
            gaps = [g for g, kind in self.gaps if kind == long]
            self.dut._log.info(f"{name} began {min(gaps):.2f} to {max(gaps):.2f} bit times after the end of a packet ({len(gaps)})")

    async def gap(self):
        await Timer(2 * self.bit, "ps")

    async def give(self, pid, address, toggle, data, endpoint=0):
        """SETUP or OUT, and its data. The answer's PID, or None."""
        await self.send(usb.token(pid, address, endpoint))
        await self.gap()
        await self.send(usb.packet(toggle, data))
        answer = await self.receive()
        return answer and answer[1]

    async def take(self, address, endpoint=0, tries=400):
        """IN until data comes: (its PID, the data). The port acknowledges it."""
        for _ in range(tries):
            await self.send(usb.token(usb.IN, address, endpoint))
            answer = await self.receive()
            assert answer, "no answer to IN"
            if answer[1] in (usb.DATA0, usb.DATA1):
                assert answer == usb.packet(answer[1], answer[2:-2]), "checksum"
                await self.gap()
                await self.send([0x80, usb.ACK])
                return answer[1], answer[2:-2]
            assert answer == [0x80, usb.NAK], f"answer {answer}"
            await self.wait(20)
        raise AssertionError("only NAK")

    async def control(self, address, request, out=()):
        """A whole control transfer; request is its 8 bytes. What was read, for a request that reads."""
        assert await self.give(usb.SETUP, address, usb.DATA0, request) == usb.ACK
        await self.wait(20)
        length, data, toggle = request[6] | request[7] << 8, [], usb.DATA1
        if request[0] & 0x80:
            while True:
                pid, part = await self.take(address)
                assert pid == toggle
                data, toggle = data + part, toggle ^ usb.DATA0 ^ usb.DATA1
                await self.wait(20)
                if len(part) < 8 or len(data) >= length:
                    break
            assert await self.give(usb.OUT, address, usb.DATA1, []) == usb.ACK
            await self.wait(20)
            return data
        for n in range(0, len(out), 8):
            assert await self.give(usb.OUT, address, toggle, out[n:n + 8]) == usb.ACK
            toggle ^= usb.DATA0 ^ usb.DATA1
            await self.wait(20)
        assert await self.take(address) == (usb.DATA1, [])
        await self.wait(20)


DEVICE = [18, 1, 0x10, 0x01, 0, 0, 0, 8, 0x09, 0x12, 0x01, 0x00, 0x00, 0x01, 0, 0, 0, 1]
REPORT = [0x05, 0x01, 0x09, 0x06, 0xA1, 0x01, 0x05, 0x07, 0x19, 0xE0, 0x29, 0xE7, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01,
          0x95, 0x08, 0x81, 0x02, 0x95, 0x01, 0x75, 0x08, 0x81, 0x01, 0x95, 0x06, 0x75, 0x08, 0x15, 0x00, 0x25, 0x65,
          0x05, 0x07, 0x19, 0x00, 0x29, 0x65, 0x81, 0x00, 0xC0]
CONFIGURATION = [9, 2, 34, 0, 1, 1, 0, 0xA0, 50,
                 9, 4, 0, 0, 1, 3, 1, 1, 0,
                 9, 0x21, 0x11, 0x01, 0, 1, 0x22, len(REPORT), 0,
                 7, 5, 0x81, 3, 8, 0, 10]


class Keyboard:
    """The microcontroller's program: reads what the chip heard, and queues what it shall say."""

    def __init__(self, host):
        self.host, self.heard, self.keys, self.typed = host, [], [], usb.DATA0
        self.address = self.configuration = 0
        cocotb.start_soon(self.run())

    async def say(self, pid, data=()):
        await self.host.message(cm.push(2, usb.packet(pid, data)))

    def answer(self, request):
        """The packets of the data stage for these 8 bytes, or None for a request it does not know."""
        kind, what, value, length = request[0], request[1], request[2] | request[3] << 8, request[6] | request[7] << 8
        if (kind, what) == (0x80, 6) and value >> 8 in (1, 2):
            data = DEVICE if value >> 8 == 1 else CONFIGURATION
        elif (kind, what, value) == (0x81, 6, 0x2200):
            data = REPORT
        elif (kind, what) == (0xC0, 1):
            data = [value & 0xFF] * 7 + [value >> 8]  # for the testbench: any bytes it likes
        elif kind & 0x80:
            return None
        else:
            if (kind, what) == (0x00, 5):
                self.next_address = value
            if (kind, what) == (0x00, 9):
                self.configuration = value
            return [(usb.DATA1, [])]
        data = data[:length]
        parts = [data[n:n + 8] for n in range(0, len(data), 8)] + ([[]] if len(data) % 8 == 0 and len(data) < length else [])
        return [(usb.DATA0 if i % 2 else usb.DATA1, part) for i, part in enumerate(parts)]

    async def run(self):
        stream, queue, token, mine, self.next_address = [], [], None, False, None
        while True:
            byte = await usb_byte(self.host)
            if byte is None:
                continue
            found, stream = usb.packets(stream + [byte])
            for p in found:
                self.heard.append(p)
                pid = p[0]
                if pid in (usb.SETUP, usb.IN, usb.OUT):
                    token, mine = pid, p[1] & 0x7F == self.address
                elif not mine:
                    pass
                elif pid == usb.DATA0 and token == usb.SETUP:  # a request: forget what was queued for the last one
                    await self.host.message(cm.clear_tx(1, 2))
                    await self.host.message(cm.clear_rx(2))
                    queue = self.answer(p[1:9])
                    if queue is None:
                        queue = []
                        await self.host.message(cm.push(2, usb.packet(usb.STALL)))
                    else:
                        await self.say(*queue[0])
                elif pid == usb.ACK and token == usb.IN and queue:  # the computer took it: the next one
                    queue.pop(0)
                    if queue:
                        await self.say(*queue[0])
                    elif self.next_address is not None:
                        self.address, self.next_address = self.next_address, None
                        for m in cm.set_registers(usb.address(self.address)):
                            await self.host.message(m)
            if not queue and self.configuration and self.keys:  # a report for endpoint 1
                queue = [(self.typed, [0, 0, self.keys.pop(0), 0, 0, 0, 0, 0])]
                self.typed ^= usb.DATA0 ^ usb.DATA1
                await self.say(*queue[0])


async def usb_byte(host):
    """The next byte the chip heard, or None. A read shows 0 for an empty FIFO, so ask first."""
    flags = (await host.message([2 << 5]))[0]
    assert not flags & 0x80, "the RX FIFO ran over"
    return (await host.message([2 << 5, 0]))[1] if flags & 1 else None


async def usb_heard(host, count):
    got = []
    while len(got) < count:
        byte = await usb_byte(host)
        got += [] if byte is None else [byte]
    return got


async def usb_start(dut, bit_ps=USB_BIT):
    await reset(dut)
    host = Host(dut, 50_000)
    host.late = True
    await host.configure(usb.c)
    port = UsbPort(dut, bit_ps)
    port.driving = True
    port._wires(0, 0)  # a bus reset, far shorter than a real one
    await Timer(50, "us")
    await port._end()
    return host, port


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_usb_answers(dut):
    """What the chip must do by itself: ACK, NAK, send a queued packet, and keep quiet otherwise."""
    host, port = await usb_start(dut)
    await port.wait(30)
    assert await port.give(usb.SETUP, 0, usb.DATA0, [0x80, 6, 0, 1, 0, 0, 64, 0]) == usb.ACK
    await port.send(usb.token(usb.IN, 0))
    assert await port.receive() == [0x80, usb.NAK], "nothing is queued"
    await port.send(usb.token(usb.IN, 9))
    assert await port.receive() is None, "IN for another device"
    await port.send(usb.token(usb.OUT, 9))
    await port.gap()
    await port.send(usb.packet(usb.DATA1, [1, 2, 3]))
    assert await port.receive() is None, "OUT for another device"
    heard = await host.read(0, 8)  # the FIFO is full by now
    assert heard == [0x80, usb.SETUP, 0x00, 0x10, 0x80, usb.DATA0, 0x80, 6]
    await host.message(cm.clear_rx(0))
    # Bytes with many 1s in them, which need stuffed bits, both ways; FE..FF 7E ends in six 1s. Then any
    # bytes. The port's clock is up to 1.5% off (0.25% is allowed) and each packet begins at any moment.
    rng = random.Random(13)
    fixed = [[0xFF] * 8, [0x00] * 8, [0xFE, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x7E], [0xFF], []]
    for n in range(45):
        data = fixed[n] if n < len(fixed) else list(rng.randbytes(rng.randrange(9)))
        port.bit = USB_BIT * rng.choice((1000, 1000, 1005, 995, 1015, 985)) // 1000
        await Timer(15_000_000 + rng.randrange(2 * USB_BIT), "ps")
        want = usb.token(usb.OUT, 0) + usb.packet(usb.DATA1, data) + [0x80, usb.ACK]
        heard = cocotb.start_soon(usb_heard(host, len(want)))
        assert await port.give(usb.OUT, 0, usb.DATA1, data) == usb.ACK
        assert await heard == want  # the chip's own ACK is heard too
        await host.message(cm.push(2, usb.packet(usb.DATA0, data)))
        await Timer(rng.randrange(2 * USB_BIT), "ps")
        want = usb.token(usb.IN, 0) + usb.packet(usb.DATA0, data) + [0x80, usb.ACK]
        heard = cocotb.start_soon(usb_heard(host, len(want)))
        assert await port.take(0) == (usb.DATA0, data)
        assert await heard == want
    assert await host.message(cm.status()) == QUIET, "bytes left behind"
    port.log_gaps()


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_usb_keyboard(dut):
    """A computer finds a keyboard, sets it up as Linux does, and reads two keys."""
    host, port = await usb_start(dut)
    keyboard = Keyboard(host)
    await port.wait(30)
    assert await port.control(0, [0x80, 6, 0, 1, 0, 0, 64, 0]) == DEVICE
    await port.control(0, [0x00, 5, 7, 0, 0, 0, 0, 0])               # SET_ADDRESS 7
    await port.wait(100)
    assert await port.control(7, [0x80, 6, 0, 1, 0, 0, 18, 0]) == DEVICE
    assert await port.control(7, [0x80, 6, 0, 2, 0, 0, 9, 0]) == CONFIGURATION[:9]
    assert await port.control(7, [0x80, 6, 0, 2, 0, 0, 34, 0]) == CONFIGURATION
    await port.control(7, [0x00, 9, 1, 0, 0, 0, 0, 0])               # SET_CONFIGURATION 1
    await port.control(7, [0x21, 10, 0, 0, 0, 0, 0, 0])              # SET_IDLE
    assert await port.control(7, [0x81, 6, 0, 0x22, 0, 0, len(REPORT), 0]) == REPORT
    await port.send(usb.token(usb.IN, 7, 1))
    assert await port.receive() == [0x80, usb.NAK], "no key is down"
    await port.control(7, [0x21, 9, 0, 2, 0, 0, 1, 0], out=[2])      # SET_REPORT: the caps lock light
    assert [0x4B, 2, *usb.packet(0, [2])[-2:]] in keyboard.heard
    keyboard.keys += [4, 0]                                          # "a" down, then up
    assert await port.take(7, 1) == (usb.DATA0, [0, 0, 4, 0, 0, 0, 0, 0])
    assert await port.take(7, 1) == (usb.DATA1, [0] * 8)
    port.log_gaps()


# ---- slow codes: host/waves.py, out through the player and back in through the recorder ----

async def follow(dut, flicker):
    """in2 hears p0. While flicker["ns"] is set, as an infrared receiver module does: low while
    p0 changes at least that often."""
    while True:
        level = int(dut.p0.value)
        drive(dut, "in2", 0 if flicker["ns"] and level else level or bool(flicker["ns"]))
        edge = await First(up := RisingEdge(dut.p0), FallingEdge(dut.p0))
        if flicker["ns"] and edge is up:
            drive(dut, "in2", 0)
            while await First(again := RisingEdge(dut.p0), Timer(flicker["ns"], "ns")) is again:
                pass


async def cec_receiver(dut, bits):
    """Pulls the last bit of every 10 low for longer, which is the acknowledge. Cells of 1 us."""
    await RisingEdge(dut.p0)  # the end of the start bit
    for i in range(bits):
        await FallingEdge(dut.p0)
        if i % 10 == 9:
            drive(dut, "p0", 0)
            await Timer(15, "us")
            drive(dut, "p0", None)


async def through(dut, levels, rest, cell, listen, quiet=32, **mode):
    c = cm.Config()
    wave_config.player(c, cell, rest=rest, **mode)
    wave_config.recorder(c, listen, quiet)
    await reset(dut)
    host = Host(dut, 65_000)
    await host.configure(c)
    await ClockCycles(dut.clk, (quiet + 30) * max(cell, listen))  # a recording of the setup itself is over
    await Timer(1, "us")
    await host.message(cm.clear_rx(2))
    data, recorded, idle = waves.pack(levels, rest), [], 0
    await host.message(cm.push(0, data[:8]))
    del data[:8]
    while idle < 6:
        reply = await host.message(cm.status()[:3] if data else cm.read(2, 0))  # no longer than needed
        if data and not reply[2] & 1:  # room in TX FIFO 0
            await host.message(cm.push(0, [data.pop(0)]))
        if reply[0] & 1 << 2:  # something in RX FIFO 2
            recorded += await host.read(2, 1)
            idle = 0
        elif not data:
            idle += 1
            await ClockCycles(dut.clk, 6 * listen)
    assert await host.message(cm.status()) == QUIET, "the host was too slow"
    return waves.unpack(recorded)


@cocotb.test(timeout_time=25, timeout_unit="ms")
async def test_waves(dut):
    """RC-5 and HDMI-CEC run faster than real to save time. SENT runs 4 times slower, because this
    test host asks for one byte at a time and cannot keep up with a recording at 2 Mbit/s."""
    await reset(dut)
    flicker = {"ns": 900}
    cocotb.start_soon(follow(dut, flicker))
    got = await through(dut, waves.rc5(5, 0x35, 1), 0, 240, 240, carrier=20)
    assert waves.rc5_read(got) == (5, 0x35, 1)
    flicker["ns"] = None
    nibbles = [1, 15, 0, 7, 12, 3]
    got = await through(dut, waves.sent(9, nibbles), 1, 4 * waves.SENT_CELL, 4 * waves.SENT_LISTEN, quiet=400)
    assert waves.sent_read(got) == [(9, nibbles)]
    acks = cocotb.start_soon(cec_receiver(dut, 20))
    got = await through(dut, waves.cec([0x4F, 0x36]), 1, 60, 60, quiet=50, open_drain=1)
    assert waves.cec_read(got) == ([0x4F, 0x36], True)
    await acks
    got = await through(dut, waves.hdlc(b"\xff\x00\x7e~chip", nrzi=True), 1, 120, 120)
    assert waves.hdlc_read(got, nrzi=True) == [list(b"\xff\x00\x7e~chip")]
