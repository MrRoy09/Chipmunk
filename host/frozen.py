"""Which protocols came after the chip design was frozen, worked out from git.

    python3 host/frozen.py            a markdown table
    python3 host/frozen.py --check    also fails if README.md has another count

The freeze is commit 88aff10: the last one that changed the units or the wiring with protocols
in mind. Later changes to src/ that serve no protocol in particular do not move it: the
comparator on each SHR (match), the FSM tables in memory blocks, the arrangement in three
equal blocks, which gave many units of the settings files another number, and the SHR showing its
byte in the clock of its last shift, which took a GLUE that only delayed the push out of 13
settings files. None of the protocols counted here needs any of them (each ran with that GLUE
before); one that does must be marked as such, not counted.
A protocol counts from the commit that first had its settings file
or, for a wave worked out by the host, its function in host/waves.py. Another role of a
protocol (I2C target, NEC in) is not counted again.
"""

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent.parent
FREEZE = "88aff10"
OWN = {  # protocol -> settings file
    "UART": "fabric", "SPI": "fabric", "I2C": "fabric", "WS2812": "ws2812", "I2S": "i2s", "1-Wire": "onewire",
    "CAN": "can", "DMX512": "dmx", "PS/2": "ps2", "NEC infrared": "nec", "DShot600": "dshot", "Wiegand": "wiegand",
    "DHT22": "dht22", "RS-485 / Modbus": "rs485", "DALI": "dali", "JTAG": "jtag", "LIN": "lin", "DCC": "dcc",
    "HX711": "hx711", "SWD": "swd", "MDIO": "mdio", "SSI": "ssi", "Quadrature": "quadrature", "Servo": "servo",
    "10BASE-T Ethernet (out)": "ethernet", "BiSS-C": "biss", "Stepper": "stepper"}
WAVES = {  # protocol -> function
    "RC-5": "rc5", "SENT": "sent", "HDMI-CEC": "cec", "HDLC": "hdlc", "Sony SIRC": "sirc", "RC-6": "rc6",
    "EV1527 433 MHz": "ev1527", "S.BUS": "sbus", "J1850 VPW": "vpw", "IRIG-B": "irig", "Qi messages": "qi",
    "EM4100": "em4100", "TM1637": "tm1637", "ARINC 429 (out)": "arinc429", "MIL-STD-1553 (out)": "mil1553"}


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, check=True).stdout.split("\n")[:-1]


def rows():
    """(the freeze commit, [(protocol, kind, commit or None, after the freeze)])"""
    freeze = FREEZE
    later = set(git("log", "--format=%h", f"{freeze}..HEAD"))
    out = []
    for name, f in OWN.items():
        assert (ROOT / f"test/{f}_config.py").exists(), f
        out.append((name, "settings", git("log", "--diff-filter=A", "--format=%h", "--", f"test/{f}_config.py")))
    source = (ROOT / "host/waves.py").read_text()
    for name, f in WAVES.items():
        assert f"\ndef {f}(" in source, f
        out.append((name, "wave", git("log", "--reverse", "--format=%h", f"-Sdef {f}(", "--", "host/waves.py")[:1]))
    return freeze, [(n, kind, c[-1] if c else None, not c or c[-1] in later) for n, kind, c in out]


def summary():
    freeze, all_rows = rows()
    after = [r for r in all_rows if r[3]]
    waves = sum(kind == "wave" for _, kind, _, _ in after)
    return (f"{len(all_rows)} protocols: {len(all_rows) - len(after)} before the chip design was frozen at `{freeze}` "
            f"and {len(after)} after it ({len(after) - waves} with settings of their own, {waves} worked out by the host)")


if __name__ == "__main__":
    print(f"**{summary()}.**\n\n| Protocol | How | First commit |\n| --- | --- | --- |")
    for name, kind, commit, after in rows()[1]:
        print(f"| {name} | {kind} | {f'`{commit}`' if commit else 'not committed yet'}{', after the freeze' if after else ''} |")
    if "--check" in sys.argv and summary() not in " ".join((ROOT / "README.md").read_text().split()):
        raise SystemExit("README.md has another count")
