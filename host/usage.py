"""How many units each protocol needs, worked out from the settings themselves.

    python3 host/usage.py            a markdown table for every test/*_config.py

Units that are wired to each other are one protocol, so several protocols in one file
come out as separate rows. Raises an error if a file has a group without a name here.
"""

import importlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).parent.parent
sys.path[:0] = [str(ROOT / "host"), str(ROOT / "test")]
import chipmunk  # noqa: E402

# (file, pins) -> name
NAMES = {
    ("fabric", (6,)): "UART send",
    ("fabric", ("in0",)): "UART receive",
    ("fabric", (0, 1, 2, 3)): "SPI controller",
    ("spi_target", (0, 1, 2, 3)): "SPI target",
    ("fabric", (4, 5)): "I2C controller, write and read",
    ("i2s", (0, 1, 2)): "I2S audio out",
    ("ws2812", (0,)): "WS2812 LED strip",
    ("onewire", (0,)): "1-Wire controller",
    ("dmx", (0,)): "DMX512 lighting out",
    ("ps2", (4, 5)): "PS/2 keyboard in",
    ("nec", (0,)): "NEC infrared out",
    ("can", (0,)): "CAN frames out",
    ("can_listen", (4,)): "CAN listener",
    ("can_ack", (0, 1)): "CAN receiver that acknowledges",
    ("can_arb", (0, 1)): "CAN sender that waits and gives way",
    ("dshot", (0,)): "DShot600 to a motor controller",
    ("wiegand", (4, 5)): "Wiegand card reader in",
    ("dht22", (0,)): "DHT22 / DHT11 sensor",
    ("rs485", (0, 1)): "RS-485 / Modbus out",
    ("dali", (0,)): "DALI lighting out",
    ("jtag", (0, 1, 2, 3)): "JTAG controller",
    ("lin", (0,)): "LIN commander, sending",
    ("lin", ("in0",)): "LIN commander, hearing the bus",
    ("dcc", (0,)): "DCC model railway out",
    ("hx711", (0, 1)): "HX711 scales",
    ("nec_listen", ("in0",)): "NEC infrared in",
    ("swd", (0, 1)): "SWD debug port",
    ("mdio", (0, 1)): "MDIO to an Ethernet chip",
    ("ssi", (0, 1)): "SSI encoder",
    ("quadrature", (0, 1)): "Quadrature encoder",
    ("servo", (0,)): "Hobby servo",
    ("ethernet", (0, 1)): "10BASE-T Ethernet out",
    ("i2c_target", (2, 3)): "I2C target",
    ("wave", (0,)): "Wave player, for the codes of host/waves.py",
    ("wave", ("in2",)): "Wave recorder, for the codes of host/waves.py",
    ("biss", (0, 1)): "BiSS-C encoder",
    ("stepper", (0,)): "Stepper motor driver (and a pin for the direction)",
    ("pair", (0, 1)): "Two-wire wave player: TM1637, ARINC 429, MIL-STD-1553 out",
    ("bridge", (0, 1, 2, 3, 6, "in0")): "UART to SPI bridge, both ways",
}


class Recorder(chipmunk.Config):
    """A Config that remembers which units are connected."""

    def __init__(self):
        super().__init__()
        self.unit, self.wires, self.states = None, [], {}

    def _connect(self, name):
        if str(name) in ("0", "1") or str(name).startswith("go"):
            return
        if m := re.match(r"(pin|in)(\d+)\.", str(name)):
            self.wires.append((self.unit, (m[1], int(m[2]))))
            return
        kind, n = chipmunk.parse(str(name))
        kind = {"txempty": "shr", "rxfull": "shr", "match": "shr",
                "crczero": "crc"}.get(kind, kind)
        if kind in ("fsm", "small"):  # small: FSM 2 to 4
            kind, n = "fsm", n // 4 + (2 if kind == "small" else 0)
        self.wires.append((self.unit, (kind, n)))

    def _local(self, port, unit, per_half, name):
        self.unit = ("fsm", self.now) if port == "fsm.in" else (port.split(".")[0], unit)
        self._connect(name)
        return super()._local(port, unit, per_half, name)

    def glue(self, g, fn, *names):
        self.unit = ("glue", g)
        for name in names:
            self._connect(name)
        super().glue(g, fn, *names)

    def shr(self, s, *args, link=None, **kwargs):
        super().shr(s, *args, link=link, **kwargs)
        if link is not None:
            self.wires.append((("shr", s), ("shr", link)))

    def fsm(self, f, inputs, rows):
        self.states[f], self.now = len(rows), f
        super().fsm(f, inputs, rows)

    def groups(self):
        """Sets of units connected to each other."""
        group = {}
        for a, b in self.wires:
            merged = group.get(a, {a}) | group.get(b, {b})
            for unit in merged:
                group[unit] = merged
        return list({id(g): g for g in group.values()}.values())


def table():
    chipmunk.Config = Recorder
    rows = {}
    for path in sorted((ROOT / "test").glob("*_config.py")):
        name = path.stem.removesuffix("_config")
        if name in ("link", "place", "cross", "match"):  # tests of the hardware, not protocols
            continue
        c = importlib.import_module(path.stem).c
        for g in c.groups():
            pins = tuple(sorted((f"in{n}" if kind == "in" else n for kind, n in g if kind in ("pin", "in")), key=str))
            count = {k: sum(kind == k for kind, _ in g) for k in ("cnt", "glue", "shr", "fsm", "crc")}
            count["states"] = sum(c.states[n] for kind, n in g if kind == "fsm")
            rows[name, pins] = (len(pins), count)
    if set(rows) != set(NAMES):
        raise SystemExit(f"names and settings differ: {set(rows) ^ set(NAMES)}")
    lines = ["| Protocol | Pins (18) | CNT (16) | GLUE (32) | SHR (5) | FSM (5) | FSM states (320 rows) | CRC (1) |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for key, name in NAMES.items():
        pins, n = rows[key]
        cells = [pins, n["cnt"], n["glue"], n["shr"], n["fsm"], n["states"], n["crc"]]
        lines.append(f"| {name} | " + " | ".join(str(x) if x else "-" for x in cells) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    print(table())
