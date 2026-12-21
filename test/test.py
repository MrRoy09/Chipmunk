# SPDX-License-Identifier: Apache-2.0
"""Chip-level tests. Pins only, so they also run on the gate level netlist in CI.

Everything the chip does here was set up through its host SPI port.
"""

import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, First, RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).parent.parent / "host"))
sys.path.insert(0, str(Path(__file__).parent))
import chipmunk as cm  # noqa: E402
from fabric_config import c as THREE_PROTOCOLS  # noqa: E402
from ws2812_config import c as WS2812  # noqa: E402

CLK_PS = 16668  # 60 MHz
BIT_PS = 520 * CLK_PS  # 115200 baud


class Host:
    """An SPI controller whose clock has nothing to do with the chip's."""

    def __init__(self, dut, half_ps=97_000):  # about 5 MHz
        self.dut, self.half = dut, half_ps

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
                got = got << 1 | int(self.dut.uo_out.value) & 1
                self._drive(0, 1, bit)
                await Timer(self.half, "ps")
            reply.append(got)
        self._drive(0, 0, 0)
        await Timer(self.half, "ps")
        self._drive(1, 0, 0)
        await Timer(2 * self.half, "ps")
        return reply

    async def configure(self, config):
        for m in cm.set_registers(config.writes()):
            await self.message(m)

    async def read(self, lane, count):
        return (await self.message(cm.read(lane, count)))[1:]


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
    dut.ena.value = 1
    dut.ui_in.value = 1
    dut.ext_oe.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 8)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)


def partner(dut, pin, value):
    """What the chip outside does with a pin: 0, 1 or None to let go."""
    oe, out = int(dut.ext_oe.value), int(dut.ext_out.value)
    bit = 1 << pin
    dut.ext_oe.value = oe | bit if value is not None else oe & ~bit
    dut.ext_out.value = out | bit if value else out & ~bit


# ---- partner chips ----

async def spi_sensor(dut, reply, heard):
    """SCK p0, MOSI p1, MISO p2, CS p7. One transfer."""
    out = [b >> i & 1 for b in reply for i in range(7, -1, -1)] + [0]
    bits = []
    await FallingEdge(dut.p7)
    partner(dut, 2, out[0])
    while True:
        await First(RisingEdge(dut.p0), RisingEdge(dut.p7))
        if int(dut.p7.value):
            break
        bits.append(int(dut.p1.value))
        await FallingEdge(dut.p0)
        await Timer(15, "ns")
        partner(dut, 2, out[len(bits)])
    partner(dut, 2, None)
    assert len(bits) % 8 == 0, f"CS rose after {len(bits)} bits"
    heard += [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


async def i2c_sensor(dut, address, heard):
    """SCL p4, SDA p5. One write, up to and including the stop."""
    while True:
        await FallingEdge(dut.p5)
        if int(dut.p4.value):
            break
    while True:
        byte = 0
        for _ in range(8):
            await RisingEdge(dut.p4)
            byte = byte << 1 | int(dut.p5.value)
            if await First(FallingEdge(dut.p4), stop := RisingEdge(dut.p5)) is stop:
                return
        heard.append(byte)
        if heard[0] == address << 1:
            await Timer(400, "ns")
            partner(dut, 5, 0)
        await RisingEdge(dut.p4)
        await FallingEdge(dut.p4)
        await Timer(100, "ns")
        partner(dut, 5, None)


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


async def uart_listener(dut, heard):
    await FallingEdge(dut.p6)
    await Timer(BIT_PS // 2, "ps")
    assert int(dut.p6.value) == 0, "bad start bit"
    byte = 0
    for i in range(8):
        await Timer(BIT_PS, "ps")
        byte |= int(dut.p6.value) << i
    await Timer(BIT_PS, "ps")
    assert int(dut.p6.value) == 1, "bad stop bit"
    heard.append(byte)


async def uart_talker(dut, data):
    for byte in data:
        for bit in [0] + [byte >> i & 1 for i in range(8)] + [1]:
            partner(dut, 3, bit)
            await Timer(BIT_PS * 98 // 100, "ps")  # 2% fast


# ---- tests ----

@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_reset_lets_go_of_every_pin(dut):
    await reset(dut)
    assert int(dut.uio_oe.value) == 0
    host = Host(dut)
    await host.configure(THREE_PROTOCOLS)
    assert int(dut.uio_oe.value) & 0b11000011 == 0b11000011
    dut.rst_n.value = 0
    await Timer(1, "ps")
    assert int(dut.uio_oe.value) == 0, "reset must not wait for a clock"


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_host_port(dut):
    """FIFO flags, clears, and a message cut short."""
    await reset(dut)
    host = Host(dut)
    assert await host.message(cm.status()) == [0x00, 0x0F, 0x0F]
    await host.message(cm.push(1, range(7)))
    assert await host.message(cm.status()) == [0x00, 0x0D, 0x0F]
    await host.message(cm.push(1, [7, 8, 9]))  # one fits, two are refused
    assert await host.message(cm.status()) == [0x20, 0x2D, 0x0F]
    await host.message(cm.push(3, [1]))
    await host.message(cm.clear_tx(1))
    assert await host.message(cm.status()) == [0x00, 0x07, 0x0F]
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
    assert await host.message(cm.status()) == [0x00, 0x07, 0x0F]


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_three_protocols_at_once(dut):
    """SPI, I2C and UART both ways, set up and used only through the host port."""
    await reset(dut)
    rng = random.Random(1)
    host = Host(dut)
    partner(dut, 3, 1)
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
        assert await host.message(cm.status()) == [0x00, 0x0F, 0x0F]


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_byte_arriving_during_a_read_is_kept(dut):
    await reset(dut)
    host = Host(dut)
    partner(dut, 3, 1)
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
    partner(dut, 3, 1)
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
        assert await host.message(cm.status()) == [0x00, 0x0F, 0x0F]


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_ws2812_strip(dut):
    """Ten LEDs, so the host has to refill the FIFO while the frame goes out."""
    await reset(dut)
    host = Host(dut)
    await host.configure(WS2812)
    colours = list(random.Random(3).randbytes(30))
    heard = []

    async def strip():
        for _ in range(8 * len(colours)):
            await RisingEdge(dut.p0)
            await Timer(525, "ns")  # between a 0 (350 ns high) and a 1 (700 ns)
            heard.append(int(dut.p0.value))

    listener = cocotb.start_soon(strip())
    await host.message(cm.push(0, colours[:8]))
    await host.message(cm.go(0))
    left = colours[8:]
    while left:
        if not (await host.message(cm.status()))[1] >> 4 & 1:  # lane 0 not full
            await host.message(cm.push(0, [left.pop(0)]))
    await listener
    assert [int("".join(map(str, heard[i:i + 8])), 2) for i in range(0, len(heard), 8)] == colours
    await Timer(60, "us")
    assert int(dut.p0.value) == 0
    assert (await host.message(cm.status()))[1] == 0x0F
