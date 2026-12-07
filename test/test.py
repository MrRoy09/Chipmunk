# SPDX-License-Identifier: Apache-2.0
"""cocotb tests for tt_um_mrroy09_chipmunk. Black box only (pins), so they also run
against the gate level netlist in CI."""

import re
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge

TOP = (Path(__file__).parent.parent / "src" / "tt_um_mrroy09_chipmunk.sv").read_text()


def _param(name):
    m = re.search(rf"parameter int {name}\s*=\s*(\d+)", TOP)
    assert m, f"{name} not found in tt_um_mrroy09_chipmunk.sv"
    return int(m.group(1))


CLOCK_HZ, BAUD = _param("CLOCK_HZ"), _param("BAUD")
CLOCK_PERIOD_NS = round(1e9 / CLOCK_HZ)
CYCLES_PER_BIT = CLOCK_HZ // BAUD


def tx(dut):
    return int(dut.uo_out.value) & 1


def busy(dut):
    return (int(dut.uo_out.value) >> 1) & 1


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, CLOCK_PERIOD_NS, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 1)


async def receive_byte(dut):
    """Decode one 8N1 frame, sampling mid-bit."""
    while tx(dut) == 1:
        await RisingEdge(dut.clk)
    await ClockCycles(dut.clk, CYCLES_PER_BIT // 2 - 1)
    assert tx(dut) == 0, "start bit did not stay low"
    byte = 0
    for i in range(8):
        await ClockCycles(dut.clk, CYCLES_PER_BIT)
        byte |= tx(dut) << i
    await ClockCycles(dut.clk, CYCLES_PER_BIT)
    assert tx(dut) == 1, f"bad stop bit after 0x{byte:02x}"
    return byte


async def strobe(dut, value):
    dut.ui_in.value = value
    dut.uio_in.value = 1
    await ClockCycles(dut.clk, 1)
    dut.uio_in.value = 0


@cocotb.test()
async def test_reset_idles_high(dut):
    await reset(dut)
    assert tx(dut) == 1
    assert busy(dut) == 0
    assert int(dut.uio_oe.value) == 0


@cocotb.test()
async def test_transmit_bytes(dut):
    await reset(dut)
    for value in (0x5A, 0xA5, 0x00, 0xFF, 0x0F):
        rx = cocotb.start_soon(receive_byte(dut))
        await strobe(dut, value)
        got = await rx
        assert got == value, f"sent 0x{value:02x}, got 0x{got:02x}"
        await ClockCycles(dut.clk, CYCLES_PER_BIT)
        assert busy(dut) == 0, "still busy after stop bit"


@cocotb.test()
async def test_strobe_while_busy_ignored(dut):
    await reset(dut)
    rx = cocotb.start_soon(receive_byte(dut))
    await strobe(dut, 0x3C)
    await ClockCycles(dut.clk, CYCLES_PER_BIT)
    assert busy(dut) == 1
    for _ in range(4):
        await strobe(dut, 0xFF)
        await ClockCycles(dut.clk, CYCLES_PER_BIT // 2)
    got = await rx
    assert got == 0x3C, f"frame corrupted: 0x{got:02x}"


@cocotb.test()
async def test_ena_gates_transmission(dut):
    await reset(dut)
    dut.ena.value = 0
    await strobe(dut, 0x55)
    await ClockCycles(dut.clk, 4 * CYCLES_PER_BIT)
    assert tx(dut) == 1, "transmitted while deselected"
    assert busy(dut) == 0
    dut.ena.value = 1
