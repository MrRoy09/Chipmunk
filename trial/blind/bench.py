"""The blind trial's bench: joins a test (the far end) to a hand-in (settings and host). See BENCH.md.

Run by run.py, which gives: TEST and HAND (folders; HAND empty for the test's own model of the near end),
SPOIL ("", "bit" or "clock"), INFO (a file for what happened), SCALE (for the model only).
"""
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import cocotb
from cocotb.triggers import Event, FallingEdge, First, RisingEdge, Timer, ValueChange
from cocotb.utils import get_sim_time

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("host", "test", "trial")]
import chipmunk as cm  # noqa: E402


def load(folder, name):
    spec = importlib.util.spec_from_file_location(f"{name}_{Path(folder).name}", Path(folder) / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def spoilt(name, message, bits):
    """One bit of the message turned over; which one comes from the test's name."""
    n = int(hashlib.sha256(f"{name}:bit".encode()).hexdigest(), 16) % (len(message) * bits)
    return [v ^ (1 << n % bits if i == n // bits else 0) for i, v in enumerate(message)], n


class Wires:
    """One end's hold on the wires, by the protocol's names. Every time is in seconds of real time."""

    def __init__(self, dut, where, scale, near=False, ins=0x1F, rest={}):
        self.dut, self.where, self.scale, self.near, self.ins, self.rest = dut, where, scale, near, ins, rest
        self.held = {}  # pin -> the level this end drives

    def now(self):
        return get_sim_time("ps") * self.scale / 1e12

    async def wait(self, seconds):
        await Timer(max(1, round(seconds * 1e12 / self.scale)), "ps")

    def get(self, name):
        try:
            return int(getattr(self.dut, self.where[name]).value)
        except ValueError:
            return 1  # nothing drives it yet

    def set(self, name, level):
        """Drive the wire to 0 or 1, or let go of it with None. Takes effect a moment later."""
        pin = self.where[name]
        kind, n = pin.rstrip("0123456789"), int(pin[-1])
        if (kind == "out" and not self.near) or (kind == "in" and self.near):
            raise ValueError(f"this end cannot drive {name}: it is on {pin}")
        if kind == "in" and level is None:
            level = self.rest[name]  # an IN is always driven: let go, and the resistor's level stays
        self.held[pin] = level
        on = [p for p, v in self.held.items() if v is not None]
        mask = lambda k, only1: sum(1 << int(p[-1]) for p in on if p.startswith(k) and (self.held[p] or not only1))  # noqa: E731
        if self.near:
            self.dut.uio_oe.value, self.dut.uio_out.value = mask("p", 0), mask("p", 1)
            self.dut.uo_out.value = mask("out", 1) << 1
        else:
            self.dut.ext_oe.value, self.dut.ext_out.value = mask("p", 0), mask("p", 1)
            if kind == "in":
                self.ins = self.ins | 1 << n if level else self.ins & ~(1 << n)
                self.dut.ext_in.value = self.ins

    def _late(self, timeout):
        return [] if timeout is None else [Timer(max(1, round(timeout * 1e12 / self.scale)), "ps")]

    async def change(self, *names, timeout=None):
        """Wait until one of these wires changes. Gives its name, or None if the timeout came first."""
        edges = {ValueChange(getattr(self.dut, self.where[n])): n for n in names}
        late = self._late(timeout)
        return edges.get(await First(*edges, *late))

    async def rise(self, name, timeout=None):
        """Wait for the edge. With a timeout: False if it did not come in that time."""
        edge = RisingEdge(getattr(self.dut, self.where[name]))
        late = self._late(timeout)
        return await First(edge, *late) is edge

    async def fall(self, name, timeout=None):
        edge = FallingEdge(getattr(self.dut, self.where[name]))
        late = self._late(timeout)
        return await First(edge, *late) is edge


class Host:
    """The computer on the chip's SPI port, about 5 MHz, a clock of its own. Messages as in host/chipmunk.py."""

    def __init__(self, dut, scale, half_ps=97_000):
        self.dut, self.scale, self.half = dut, scale, half_ps
        self.started, self.sets = False, 0  # settings written again after the start are counted

    async def message(self, data):
        if self.started and data[0] >> 5 == 0:
            self.sets += 1
        reply = []
        self.dut.spi.value = 0
        await Timer(2 * self.half, "ps")
        for byte in data:
            got = 0
            for i in range(7, -1, -1):
                bit = byte >> i & 1
                self.dut.spi.value = bit << 2
                await Timer(self.half, "ps")
                got = got << 1 | (str(self.dut.miso.value) == "1")
                self.dut.spi.value = bit << 2 | 2
                await Timer(self.half, "ps")
            reply.append(got)
        self.dut.spi.value = 0
        await Timer(self.half, "ps")
        self.dut.spi.value = 1
        await Timer(2 * self.half, "ps")
        return reply

    async def configure(self, config):
        for m in cm.set_registers(config.writes()):
            await self.message(m)

    async def push(self, lane, data):
        await self.message(cm.push(lane, data))

    async def go(self, *lanes):
        await self.message(cm.go(*lanes))

    async def read(self, lane, count):
        """[how many bytes wait, and the overflow flag], then the bytes."""
        reply = await self.message(cm.read(lane, count))
        return reply[0], reply[1:]

    async def status(self):
        """Four bytes, a bit per lane: TX empty, TX full, RX full, RX overflowed."""
        return (await self.message(cm.status()))[1:]

    async def wait(self, seconds):
        await Timer(max(1, round(seconds * 1e12 / self.scale)), "ps")


@cocotb.test()
async def run(dut):
    test_dir, hand_dir = os.environ["TEST"], os.environ.get("HAND", "")
    test = load(test_dir, "far")
    spoil = os.environ.get("SPOIL", "")
    message, answer, info = list(getattr(test, "MESSAGE", [])), list(getattr(test, "ANSWER", [])), {}
    if spoil == "bit":  # anywhere in what the two ends are to send
        both, info["bit"] = spoilt(Path(test_dir).name, message + answer, getattr(test, "BITS", 8))
        message, answer = both[:len(message)], both[len(message):]
    names = list(test.WIRES)
    if hand_dir:
        hand = load(hand_dir, "near")
        scale, where = getattr(hand, "SCALE", 1), dict(hand.WIRES)
        if scale != 1:
            hand.REAL.writes()  # scaled settings must come with the same at real time, every value in range
        if sorted(where) != sorted(names) or len(set(where.values())) != len(names):
            raise ValueError(f"the hand-in's wires {where} are not the test's {names}")
    else:
        scale, where = int(os.environ.get("SCALE", 1)), {n: f"p{i}" for i, n in enumerate(names)}
    info.update(scale=scale, where=where, message=message, answer=answer)

    # The board: each wire's resistor, and an IN at its rest level. Then reset.
    pulls, ins = 0xFF, 0x1F
    for name, pin in where.items():
        if not test.WIRES[name] and pin.startswith("p"):
            pulls &= ~(1 << int(pin[-1]))
        if not test.WIRES[name] and pin.startswith("in"):
            ins &= ~(1 << int(pin[-1]))
    dut.pull.value, dut.ext_in.value = pulls, ins
    await Timer(200, "ns")
    dut.rst_n.value = 1
    await Timer(200, "ns")

    over, objections = Event(), {}

    async def guard(who, job):
        try:
            info[f"{who}_gave"] = await job
        except Exception as e:  # an end that objects stops the run; sigrok still judges what was recorded
            objections[who] = repr(e)
            over.set()
        info[f"{who}_done"] = get_sim_time("ps") * scale / 1e12

    cocotb.start_soon(guard("far", test.far(Wires(dut, where, scale, ins=ins, rest=test.WIRES), answer)))
    host = Host(dut, scale)
    if hand_dir:
        await host.configure(hand.c)
        host.started = True
        near = guard("host", hand.host(host, message))
    else:
        near = guard("model", test.ideal(Wires(dut, where, scale, near=True), message))
    info["start"] = get_sim_time("ps") * scale / 1e12

    async def main():
        await near
        quiet = getattr(test, "QUIET", None)
        while quiet is not None:  # until no wire has moved for that long
            moves = [ValueChange(getattr(dut, pin)) for pin in where.values()]
            if await First(*moves, calm := Timer(max(1, round(quiet * 1e12 / scale)), "ps")) is calm:
                break
        over.set()

    cocotb.start_soon(main())
    limit = Timer(round(test.TIME * 1e12 / scale), "ps")
    if await First(over.wait(), limit) is limit:
        info["limit"] = True  # the test's TIME ran out; not an error by itself
    info.update(objections=objections, sets_after_start=host.sets, end=get_sim_time("ps") * scale / 1e12)
    Path(os.environ["INFO"]).write_text(json.dumps(info))
