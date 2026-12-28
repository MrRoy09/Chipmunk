# The blind trial's bench

`RULES.md` says who does what. This page says in what form: a **test** (far end, by the test author) and a **hand-in** (settings and
host program, by the settings author) are written apart and joined by `bench.py`. Neither names a pin of the other.

```
python run.py <test folder> <hand-in folder>            the chip's RTL, judged by sigrok
python run.py <test folder> <hand-in folder> netlist    the laid-out chip
python run.py <test folder> <hand-in folder> bit        spoilt: one bit of what is sent turned over
python run.py <test folder> <hand-in folder> clock      spoilt: the chip's clock 15% slow
python run.py <test folder> ideal                       no chip: the test's own model of the near end
```

The chip is `src/tt_um_mrroy09_chipmunk.sv` or its netlist, in `tb.v`, reached through its pins only: the host's three SPI wires, 8 PINs
(either way), 5 INs (to the chip), 7 OUTs (from the chip). A PIN that nobody drives is pulled to its wire's rest level. Two examples: `examples/`.

## A test: `sheet.md` and `far.py`

`sheet.md` is the one page the settings author gets: the wires by name, who drives each, its rest level, the speed, what the chip is to
send, what the far end answers, and when the run ends. `far.py` stays sealed until every hand-in is in. It has:

| Name | What it is |
| --- | --- |
| `WIRES` | `{name: rest level}`, at most 8. The level is the board's resistor: what the wire shows while nobody drives it |
| `MESSAGE` | whole numbers the chip is to send, in the form the sheet describes; may be missing |
| `ANSWER` | whole numbers the far end is to send; may be missing |
| `BITS` | bits in each of those numbers, 8 if not given |
| `far(w, answer)` | the far end. Starts after the reset, before the settings go in, and runs to the end |
| `ideal(w, message)` | a model of the near end, in place of the chip. With it the author checks `far` and `WANT` before sealing |
| `TIME` | seconds; the run ends this long after the settings are in, at the latest |
| `QUIET` | seconds, optional: the run ends once the host has returned and no wire has moved for this long |
| `RATE` | samples a second for sigrok |
| `DECODE` | sigrok's `-P`, wires by name in braces: `"spi:clk={sck}:mosi={mosi}"` |
| `WANT` | strings that sigrok's output must show, in this order |
| `OWN_CLOCK` | true if the chip sends the clock, so that a slow chip is still right (`RULES.md`, the second spoilt run) |
| `MORE`, `ALLOW`, `LAST`, `TAIL`, `CUT`, `SR` | as in `../judge.py` |

`w` holds the wires by name. Times are seconds of real time, also when the run is scaled.

```
w.get("sda")            0 or 1                       await w.wait(50e-6)
w.set("sda", 0)         drive; None lets go          w.now()
await w.fall("sda")     and rise; timeout=seconds gives False when it runs out
await w.change("sck", "cs")   the name of the wire that moved; timeout=seconds gives None
```

If `far` or the host raises an error, the run ends there and is a fail, whatever sigrok shows.

## A hand-in: `near.py`

| Name | What it is |
| --- | --- |
| `c` | the settings, a `chipmunk.Config`. The bench writes `c.writes()` through the SPI port |
| `WIRES` | `{name: pin}` for every wire of the sheet: `"p0"` to `"p7"`, `"in0"` to `"in4"`, `"out0"` to `"out6"` |
| `host(h, message)` | the host program. It must send the message it is given: the spoilt run gives another |
| `SCALE`, `REAL` | optional, for slow protocols (below) |

```
await h.push(lane, bytes)      await h.go(lane, ...)       await h.read(lane, count)   -> (waiting, bytes)
await h.status()               await h.wait(seconds)       await h.message(bytes)      any message of host/chipmunk.py
```

The host talks SPI at about 5 MHz and sees nothing but the chip's replies. Settings it writes after the start are counted and reported.
What `host` returns is kept with the record.
To wait for a byte, ask with `h.read(lane, 0)` until the flag is 1, then read it: `h.read(lane, 1)` takes a byte that arrives during the command, though its flag says 0.

## Slow protocols

`../RULES.md`: if one message takes over 20 ms, every time in the settings may be divided by a whole number. The hand-in then gives `SCALE`,
`c` built at that scale, and `REAL`, the same settings at real time, which must build. The bench runs the far end `SCALE` times faster and gives sigrok
the record stretched back. A scaled run that is over within 20 ms of the host's start is a fail.

## The judge

sigrok-cli in Docker without a network: `sigrok-cli:local` (`../Dockerfile`) if every decoder is in `../catalogue.txt`, else
`sigrok-dev:71f4514` (`Dockerfile`). It gets the test's wires only, sampled from the reset on. **Pass**: every string of `WANT` in order,
no line with error, warning, invalid or unknown that `ALLOW` does not list, no decoder that breaks, and no objection from either end. A spoilt run is **refused**
if sigrok's part of that fails. The bit that is turned over comes from SHA-256 of `<test's name>:bit`, over `MESSAGE` and `ANSWER` together.

The netlist is that of GitHub's build of `1d350f6` (SHA-256 `e1334eae…`), given as `NETLIST`; the kit is at `PDK_ROOT`.
