# SPDX-License-Identifier: Apache-2.0
"""Chip-level tests. Pins only, so they also run on the gate level netlist in CI.

Everything the chip does here was set up through its host SPI port.
"""

import copy
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, First, RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).parent.parent / "host"))
sys.path.insert(0, str(Path(__file__).parent))
import chipmunk as cm  # noqa: E402
from bridge_config import c as BRIDGE  # noqa: E402
from can_config import c as CAN, frame_bits, frame_bytes, frame_length  # noqa: E402
import can_listen_config  # noqa: E402
from fabric_config import c as THREE_PROTOCOLS  # noqa: E402
from i2s_config import c as I2S  # noqa: E402
from onewire_config import c as ONEWIRE  # noqa: E402
from spi_target_config import c as SPI_TARGET  # noqa: E402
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
        assert await self.message(cm.status()) == [0x00, 0x0F, 0x0F], "setting up left junk in a FIFO"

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
    """What the chip outside does with a pin: 0, 1 or None to let go.
    Takes effect a moment later: wait before changing another pin."""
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


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_spi_target(dut):
    """Somebody else's SPI controller, 4 MHz. SCK p0, MOSI p1, MISO p2, CS p3."""
    await reset(dut)
    rng = random.Random(4)
    host = Host(dut)
    partner(dut, 0, 0)
    await Timer(1, "ns")
    partner(dut, 3, 1)
    await host.configure(SPI_TARGET)
    for n in (1, 3, 8):
        sent, reply, got = rng.randbytes(n), rng.randbytes(n), []
        await host.message(cm.push(0, reply))
        assert not int(dut.uio_oe.value) & 0b100, "drives MISO while not selected"
        partner(dut, 3, 0)
        await Timer(200, "ns")
        for byte in sent:
            value = 0
            for i in range(7, -1, -1):
                partner(dut, 1, byte >> i & 1)
                await Timer(125_300, "ps")
                value = value << 1 | int(dut.p2.value)
                partner(dut, 0, 1)
                await Timer(125_300, "ps")
                partner(dut, 0, 0)
                await Timer(1, "ns")
            got.append(value)
        await Timer(125_300, "ps")
        partner(dut, 3, 1)
        await Timer(200, "ns")
        assert got == list(reply)
        assert await host.read(0, n) == list(sent)
        assert await host.message(cm.status()) == [0x00, 0x0F, 0x0F]


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_i2s_audio(dut):
    """Six stereo samples, more than the FIFO holds. SCK p0, SD p1, WS p2."""
    await reset(dut)
    host = Host(dut)
    await host.configure(I2S)
    data = list(random.Random(5).randbytes(24))
    words = []

    async def audio_chip():
        bits, side = [], 0
        while len(words) < len(data) // 2:
            await RisingEdge(dut.p0)
            bits.append(int(dut.p1.value))
            if int(dut.p2.value) != side:  # the last bit of a word comes with the change
                assert len(bits) == 16, f"word of {len(bits)} bits"
                words.append((side, int("".join(map(str, bits)), 2)))
                bits, side = [], side ^ 1

    listener = cocotb.start_soon(audio_chip())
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
    assert await host.message(cm.status()) == [0x00, 0x0F, 0x0F]


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_uart_spi_bridge(dut):
    """UART in on p3, SPI on p0 p1 p2 p7, the replies out on p6. The host only sets it up."""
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
    assert await host.message(cm.status()) == [0x00, 0x0F, 0x0F]


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_can_frames(dut):
    """Decode frames on p0 the way a CAN receiver would: destuff, then check the CRC."""
    await reset(dut)
    rng = random.Random(7)
    host = Host(dut, half_ps=48_000)  # 10 MHz, to keep up with the longest frame
    await host.configure(CAN)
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
    assert await host.message(cm.status()) == [0x00, 0x0F, 0x0F]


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
            reply = await host.message([0x22])  # nothing but "is a byte waiting?"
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
    assert await host.message(cm.status()) == [0x00, 0x0F, 0x0F]
