![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Chipmunk

A chip that speaks serial protocols without running a program. It holds small generic units (counters, shift
registers, logic tables, state tables, pins, FIFOs) and the wires to connect them. A host loads the connections over SPI, and
the units become a UART, an SPI controller, a USB device, or several protocols at once.

Made for the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/)
on [Tiny Tapeout](https://tinytapeout.com): SystemVerilog, IHP CMOS5L, 8x4 tiles, 60 MHz.

| | |
| --- | --- |
| **Protocols** | 60 protocols, one per specification: the 42 of the freeze experiment and 18 later ones ([list and limits](docs/protocols.md)) |
| **Added after the design was fixed** | 42 protocols: 10 before the chip design was frozen at `88aff10` and 32 after it (17 with settings of their own, 15 worked out by the host) |
| **Judged by someone else's tool** | sigrok's decoders read the chip's wires for 100 of the 102 protocols and devices in its list ([results](trial/RESULTS.md)) |
| **At once** | up to five different protocols; 700 of the 703 pairs tried fit together |
| **Proven** | each unit, the wiring, the host port, and that protocols sharing the chip cannot disturb each other |
| **Not yet** | everything here is simulation and proof: no FPGA, no silicon, no real device on the wires |

## How it works

There is no processor and no instruction. A UART receiver, for example, is a counter started by the falling
edge of the start bit, whose ticks shift the pin into a shift register, and a second counter that knows when the byte is
complete. This is all of it:

```python
from chipmunk import Config, set_registers

c = Config()
c.glue(5, lambda fall, busy: fall & (1 ^ busy), "in0.fall", "glue9")                      # a start bit
c.glue(9, lambda start, busy, done: start | busy & (1 ^ done), "glue5", "glue9", "cnt3")  # busy
c.cnt(2, period=519, start_value=260, start="glue5", en="glue9")                          # 115200 baud
c.cnt(3, period=8, start="glue5", en="cnt2")                                              # 8 bits
c.shr(1, lsb_first=1, shift="cnt2", din="in0.level", push="cnt3")                         # the byte
messages = set_registers(c.writes())                                                      # to send over SPI
```

| Unit | On the chip | What it does |
| --- | --- | --- |
| CNT | 18 | counts clocks or events and ticks |
| SHR | 6 | 8-bit shift register with a FIFO each way and a comparator |
| GLUE | 36 | any function of 4 signals, with a flip-flop |
| FSM | 5 | steps through a table of up to 64 rows in an SRAM block |
| CRC | 1 | checksum of 1 to 16 bits |
| PIN, OUT, IN | 8, 7, 5 | drive a pin, listen to it, find its edges |

The units sit in three equal blocks. Inside a block they are wired through a crossbar; a few wires and links between FIFOs join
the blocks, so the chip can also convert between protocols (UART, SPI, I2C, CAN) with no host once it is set up.
Each block starts and stops by itself. The pinout and the host's commands are in [docs/info.md](docs/info.md).

Several protocols at once are placed for you (run in `test/`, with `../host` on the path):

```python
from place import place
from protocols import PROTOCOLS

chip, where = place({name: PROTOCOLS[name] for name in ("i2c", "ps2", "uart_send", "ws2812", "spi")})
```

## Running it

Needs Icarus Verilog, Verilator and Python 3; `uv` for the chip-level tests, Docker for the proofs.

```bash
make lint            # Verilator, all warnings
make -j8 unit        # 59 unit tests: every unit, and the protocols against models of the other side
make sim             # 25 tests of the whole chip through its pins and the SPI host port
make formal          # the proofs
make formal-broken   # do the proofs notice bugs? 115 broken versions
```

## How it was checked

- **Tests.** Protocols run against models of what is on the other end, such as a computer that
  sets up a USB keyboard and reads its keys, or a CAN bus with a rival sender. Five protocols run at once through the pins.
- **sigrok.** The rules were written first, then 20 of sigrok's 102 decoders were drawn by a public random number: 20 of 20 passed. Then all the
  others were done: 100 of 102. Many are devices on SPI or I2C, so this is not a count of protocols, and a pass is a few messages, not conformance.
- **Proofs**, for any length of time and not up to a bound. Each unit does what the top of its file in `formal/` promises; the wiring is what the
  library says; the host port turns SPI into the right register writes. `make formal-broken` puts in bugs and checks that each is noticed.
- **Isolation.** Take any set of units that listen only to each other. Whatever the rest of the chip is
  set to, hears or is sent, those units do the same on every clock (`formal/isolation.py`). So a protocol does next to others what
  it does alone. `place()` checks that what it places has no ties. Not covered: whether one SPI port is fast enough for
  all of them, and anything electrical.
- **Layout.** The final design was laid out with Tiny Tapeout's flow: 668,133 um² of cells and 76,202 um² of SRAM, 62% full, 4.94 ns to
  spare at 60 MHz in the slow corner, no routing, antenna, LVS or DRC errors, and Tiny Tapeout's precheck passes. All 25 tests of
  the whole chip pass on that netlist too. They check its logic; gate delays are covered by the timing analysis.

## What it does not do

- Nothing faster than a 60 MHz chip can sample: no 100 Mbit/s Ethernet, no high-speed USB.
- No QSPI and no 4-bit SD cards; no USB host; no CAN FD.
- Some protocols go one way only, such as S/PDIF, ARINC 429 and MIL-STD-1553, which it sends.
- No I2C clock stretching yet.

[docs/protocols.md](docs/protocols.md) has the whole list, with reasons.

## Where things are

| Path | What |
| --- | --- |
| `src/` | the chip: the units, `block.sv`, `fabric.sv`, `host_port.sv`, and the top level `tt_um_mrroy09_chipmunk.sv` |
| `host/chipmunk.py` | from named connections to register writes and SPI messages |
| `host/place.py` | puts several protocols on the chip at once |
| `host/waves.py` | codes that the host works out and the chip plays or records |
| `host/usage.py`, `host/frozen.py` | the units each protocol needs; the count of protocols, from git |
| `test/*_config.py` | the settings, one file for each protocol; start with `fabric_config.py` |
| `test/*_tb.sv`, `test/codes.py`, `test/test.py` | unit tests; codes against receivers of their own; tests of the whole chip |
| `formal/` | the proofs |
| `trial/` | the sigrok trial: rules, draw, settings, results |

Licence: Apache 2.0.
