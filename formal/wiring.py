#!/usr/bin/env python3
"""Writes wiring_formal.sv: what src/fabric.sv and src/block.sv promise about the wires between units.

The units are taken out: their outputs may do anything at any time, which includes all that the real
ones do. What must hold for every order of register writes and any length of time:
  - Settings. If the last writes are those that host/chipmunk.py makes for start="glue3", the start
    of that counter is the output of GLUE 3, and so for every input of every unit and every signal the
    library offers there. A select value that the library never writes for an input gives 0 (a GLUE's
    5-bit select has no such value). Periods, tables and all other settings reach their unit bit for bit.
  - Rows. Writing the two bytes of row r of FSM f, high byte first, writes that row there and nowhere else.
  - Run. The units of a block that is stopped are in reset; its FIFOs and synchronisers are not, and
    no unit takes from or adds to a FIFO.
  - Lanes. SHR s and its two FIFOs are joined. With a link, a byte leaves RX FIFO r in the same clock in
    which it enters TX FIFO s, when there is one and there is room, and never otherwise.
  - CROSS wires and OUTs come one clock late and are 0 in a stopped block. Each PIN, IN and OUT is on its
    own pad.
  - The overflow flag of a lane is set by a push into its full RX FIFO and stays until a clear.

The numbers come from the calls of host/chipmunk.py, not from src/, so this also says that the chip and
the library mean the same thing.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host"))
import chipmunk as cm

COUNT = {kind: sum(n) for kind, n in cm.UNITS.items()}
regs, joined, model = set(), {}, []
settings, late, wires = [], [], []  # what is claimed


def at(kind, n, port, width=1):
    """A port of a unit, by the name it has once the design is flat."""
    if kind == "crc":
        name = f"dut.u_crc.{port}"
    else:
        b, i = cm.locate("shr" if kind in ("tx", "rx") else kind, n)
        cell = {"tx": f"g_shr[{i}].tx", "rx": f"g_shr[{i}].rx", "fsm": f"g_fsm[{i}].g_have.u",
                "pin": f"g_pin[{i}].g_have.u", "in": f"g_in[{i}].g_have.u"}.get(kind, f"g_{kind}[{i}].u")
        name = f"dut.g_block[{b}].u.{cell}.{port}"
    assert joined.setdefault(name, width) == width, name
    return f"\\{name} "


def reg(addr):
    regs.add(addr)
    return f"r{addr:03x}"


def bit(where):
    return f"{reg(where[0])}[{where[1]}]"


def check(what):
    wires.append(what)


def wire(name):
    """The signal the library calls by this name."""
    if name in ("0", "1"):
        return f"1'b{name}"
    kind, unit, n, k = cm.parse(name)
    return {"glue": lambda: at("glue", n, "y"), "cnt": lambda: at("cnt", n, "tick"), "go": lambda: f"go[{n}]",
            "shr": lambda: at("shr", n, "dout"), "match": lambda: at("shr", n, "match"),
            "txempty": lambda: at("tx", n, "empty"), "rxfull": lambda: at("rx", n, "full"),
            "crc": lambda: at("crc", 0, "out"), "crczero": lambda: at("crc", 0, "zero"),
            "cross": lambda: f"cross[{n}]",
            "fsm": lambda: at("fsm", n, "out", 4) + f"[{k}]"}.get(kind, lambda: at(unit, n, kind))()


NAMES = (["0", "1", "crc", "crczero"]
         + [f"{kind}{n}" for kind in ("glue", "cnt", "shr", "cross") for n in range(COUNT[kind])]
         + [f"{kind}{n}" for kind in cm.LANE for n in range(COUNT["shr"])]
         + [f"{unit}{n}.{kind}" for unit in ("pin", "in") for n in range(COUNT[unit]) for kind in ("level", "rise", "fall")]
         + [f"fsm{n}.{k}" for n in range(COUNT["fsm"]) for k in range(4)])


def library(kind, *args, **settings):
    """The registers the library writes for one unit."""
    config = cm.Config()
    getattr(config, kind)(*args, **settings)
    return config.regs


def allowed(call):
    """name -> registers, for the names the library takes."""
    found = {}
    for name in NAMES:
        try:
            found[name] = call(name)
        except ValueError:
            pass
    return found


def chosen(call):
    """What an input should carry, from the one register in which the library's writes differ."""
    written = allowed(call)
    changing = {a for r in written.values() for a in r if r[a] != written["0"][a]}
    assert len(changing) == 1, changing
    addr = changing.pop()
    return choice(addr, 6, {r[addr]: name for name, r in written.items()}, len(written))


def choice(addr, bits, offers, count):
    assert len(offers) == count and max(offers) < 1 << bits
    terms = [f"({reg(addr)}[{bits - 1}:0] == {v} && {wire(name)})" for v, name in sorted(offers.items()) if name != "0"]
    return "(" + " ||\n         ".join(terms) + ")"


def setting(port, width, call):
    """Each bit of a setting is the register bit that the library sets for it."""
    zero = call(0)
    for k in range(width):
        [(addr, value)] = [(a, v ^ zero[a]) for a, v in call(1 << k).items() if v != zero[a]]
        assert bin(value).count("1") == 1
        check(f"{port}{f'[{k}]' if width > 1 else ''} == {bit((addr, value.bit_length() - 1))}")


def run(b):
    return f"{reg(cm.RUN)}[{b}]"


# ---- units held by run ----
for n in range(COUNT["cnt"]):
    b = cm.locate("cnt", n)[0]
    check(f"{at('cnt', n, 'rst_n')} == (rst_n && {run(b)})")
    setting(at("cnt", n, "period", 16), 16, lambda v: library("cnt", n, period=v))
    setting(at("cnt", n, "start_value", 16), 16, lambda v: library("cnt", n, period=0, start_value=v))
    for port in "start", "en":
        check(f"{at('cnt', n, port)} == {chosen(lambda name: library('cnt', n, period=0, **{port: name}))}")

for n in range(COUNT["glue"]):
    b = cm.locate("glue", n)[0]
    check(f"{at('glue', n, 'rst_n')} == (rst_n && {run(b)})")
    base = cm.address("glue", n)
    # The library builds the table from a function; bit v of it is the answer to inputs v.
    setting(at("glue", n, "lut", 16), 16, lambda v: {base: v & 0xFF, base + 1: v >> 8})
    heard = {name: cm.signal(b, name) for name in allowed(lambda name: cm.signal(b, name))}
    for k in range(4):
        offers = {cm.glue_select(k, i): name for name, i in heard.items() if k in cm.glue_reach(i)}
        count = sum(k in cm.glue_reach(i) for i in heard.values())
        check(f"{at('glue', n, 'in', 4)}[{k}] == {choice(base + 2 + k, 5, offers, count)}")

for f in range(COUNT["fsm"]):
    b = cm.locate("fsm", f)[0]
    check(f"{at('fsm', f, 'rst_n')} == rst_n && {at('fsm', f, 'run')} == {run(b)}")
    probe = cm.Config()
    offered = allowed(lambda name: probe._local("fsm.in", f, b, name))
    for k in range(8):
        offers = {i: name for name, i in offered.items() if k in cm.fsm_reach(i)}
        check(f"{at('fsm', f, 'in', 8)}[{k}] == {choice(cm.address('fsm', f) + k, 6, offers, len(offers))}")
    # The last two writes were the high and the low byte of a row.
    low = cm.rows_address(f)
    check(f"{at('fsm', f, 'load')} == (cfg_we && cfg_addr >= {low} && cfg_addr < {low + 128} && cfg_addr[0])")
    check(f"!{at('fsm', f, 'load')} || {at('fsm', f, 'load_addr', 6)} == (cfg_addr - {low}) / 2")
    check(f"!({at('fsm', f, 'load')} && last_addr == cfg_addr - 1) || {at('fsm', f, 'load_row', 16)} == {{last_data, cfg_data}}")

# ---- lanes ----
LANES = range(COUNT["shr"])


def moves(s, r):
    """TX FIFO s is linked to RX FIFO r, which has a byte, and there is room."""
    addr = cm.address("shr", s)
    return (f"(({reg(addr)} & 8'h74) == {library('shr', s, link=r)[addr]} && !{at('rx', r, 'empty')} && "
            f"!{at('tx', s, 'full')})")


for s in LANES:
    b = cm.locate("shr", s)[0]
    check(f"{at('shr', s, 'rst_n')} == (rst_n && {run(b)})")
    setting(at("shr", s, "lsb_first"), 1, lambda v: library("shr", s, lsb_first=v))
    setting(at("shr", s, "start_bit"), 1, lambda v: library("shr", s, start_bit=v))
    setting(at("shr", s, "match_value", 8), 8, lambda v: library("shr", s, match=v))
    setting(at("shr", s, "match_mask", 8), 8, lambda v: library("shr", s, match=0, mask=v))
    for port in "shift", "din":
        check(f"{at('shr', s, port)} == {chosen(lambda name: library('shr', s, **{port: name}))}")
    check(f"{at('shr', s, 'load')} == ({run(b)} && {chosen(lambda name: library('shr', s, load=name))})")
    check(f"{at('rx', s, 'push')} == ({run(b)} && {chosen(lambda name: library('shr', s, push=name))})")
    check(f"{at('tx', s, 'pop')} == {at('shr', s, 'load')}")
    check(f"{at('shr', s, 'data_in', 8)} == {at('tx', s, 'data_out', 8)} && {at('shr', s, 'empty')} == {at('tx', s, 'empty')}")
    check(f"{at('rx', s, 'data_in', 8)} == {at('shr', s, 'data_out', 8)}")
    for fifo in "tx", "rx":
        check(f"{at(fifo, s, 'rst_n')} == rst_n && {at(fifo, s, 'clear')} == {fifo}_clear[{s}]")
        check(f"{fifo}_empty[{s}] == {at(fifo, s, 'empty')} && {fifo}_full[{s}] == {at(fifo, s, 'full')}")
    check(f"rx_data[{8 * s}+:8] == {at('rx', s, 'data_out', 8)}")

    link = f"{reg(cm.address('shr', s))}[2]"
    check(f"{at('tx', s, 'push')} == ({link} ? ({' || '.join(moves(s, r) for r in LANES)}) : tx_push[{s}])")
    check(f"{link} || {at('tx', s, 'data_in', 8)} == tx_data")
    for r in LANES:
        check(f"!{moves(s, r)} || {at('tx', s, 'data_in', 8)} == {at('rx', r, 'data_out', 8)}")
    check(f"{at('rx', s, 'pop')} == (rx_pop[{s}] || {' || '.join(moves(to, s) for to in LANES)})")

    model.append(f"overflow[{s}] <= rst_n && !rx_clear[{s}] && (overflow[{s}] || ({at('rx', s, 'push')} && {at('rx', s, 'full')}));")
    late.append(f"rx_overflow[{s}] == overflow[{s}]")

# ---- CROSS, pads, CRC ----
for x in range(COUNT["cross"]):
    model.append(f"cross[{x}] <= rst_n && {run(cm.locate('cross', x)[0])} && {chosen(lambda name: library('cross', x, glue=name))};")
    b, i = cm.locate("cross", x)
    late.append(f"cross[{x}] == \\dut.g_block[{b}].u.cross_out [{i}]")
    joined[f"dut.g_block[{b}].u.cross_out"] = 3

for p in range(COUNT["pin"]):
    b = cm.locate("pin", p)[0]
    check(f"{at('pin', p, 'rst_n')} == rst_n && {at('pin', p, 'pad_in')} == pad_in[{p}]")
    check(f"pad_out[{p}] == {at('pin', p, 'pad_out')} && pad_oe[{p}] == {at('pin', p, 'pad_oe')}")
    setting(at("pin", p, "open_drain"), 1, lambda v: library("pin", p, open_drain=v))
    check(f"{at('pin', p, 'out')} == {chosen(lambda name: library('pin', p, out=name))}")
    check(f"{at('pin', p, 'oe')} == ({run(b)} && {chosen(lambda name: library('pin', p, oe=name))})")
for i in range(COUNT["in"]):
    check(f"{at('in', i, 'rst_n')} == rst_n && {at('in', i, 'pad_in')} == only_in[{i}]")
for o in range(COUNT["out"]):
    model.append(f"outs[{o}] <= rst_n && {run(cm.locate('out', o)[0])} && {chosen(lambda name: library('out', o, out=name))};")
    late.append(f"only_out[{o}] == outs[{o}]")

check(f"{at('crc', 0, 'rst_n')} == (rst_n && {run(0)})")
setting(at("crc", 0, "poly", 16), 16, lambda v: {cm.CRC: v & 0xFF, cm.CRC + 1: v >> 8})
setting(at("crc", 0, "ones"), 1, lambda v: library("crc", 1, 16, ones=v))
setting(at("crc", 0, "invert"), 1, lambda v: library("crc", 1, 16, invert=v))
for port in "clear", "en", "send", "din":
    check(f"{at('crc', 0, port)} == {chosen(lambda name: library('crc', 1, 16, **{port: name}))}")

# ---- the chip's registers hold what the host wrote ----
for a in sorted(regs):
    if a < cm.RUN:
        joined[f"dut.g_block[{a >> 8}].u.cfg"] = 8 * 0xCB
        settings.append(f"r{a:03x} == \\dut.g_block[{a >> 8}].u.cfg [{8 * (a & 0xFF)}+:8]")
for name, width, what in (("run", 3, "r300[2:0]"), ("poly", 16, "{r309, r308}"), ("ones", 1, "r30a[0]"), ("invert", 1, "r30a[1]"),
                          ("crc_sel", 24, "{r30e[5:0], r30d[5:0], r30c[5:0], r30b[5:0]}")):
    joined[f"dut.{name}"] = width
    settings.append(f"\\dut.{name} == {what}")
joined["dut.row_hi"] = 8
settings.append("!(last_addr[10] && !last_addr[0]) || \\dut.row_hi == last_data")

print(f"""// Made by formal/wiring.py, which says what this shows. Do not edit.
`default_nettype none
// Three proofs, each of which uses only those before it.
`ifdef PROVE_SETTINGS
`define SETTINGS assert
`else
`define SETTINGS assume
`endif
`ifdef PROVE_LATE
`define LATE assert
`else
`define LATE assume
`endif

module wiring_formal (
    input wire        clk,
    input wire        rst_n,
    input wire        cfg_we,
    input wire [10:0] cfg_addr,
    input wire [ 7:0] cfg_data,
    input wire [ 5:0] go,
    input wire [ 7:0] tx_data,
    input wire [ 5:0] tx_push,
    input wire [ 5:0] tx_clear,
    input wire [ 5:0] rx_pop,
    input wire [ 5:0] rx_clear,
    input wire [ 7:0] pad_in,
    input wire [ 4:0] only_in
);

  wire [5:0] tx_empty, tx_full, rx_empty, rx_full, rx_overflow;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;
  wire [6:0] only_out;

  fabric dut (
      .clk(clk), .rst_n(rst_n), .cfg_we(cfg_we), .cfg_addr(cfg_addr), .cfg_data(cfg_data), .go(go),
      .tx_data(tx_data), .tx_push(tx_push), .tx_clear(tx_clear), .tx_empty(tx_empty), .tx_full(tx_full),
      .rx_data(rx_data), .rx_pop(rx_pop), .rx_clear(rx_clear), .rx_empty(rx_empty), .rx_full(rx_full),
      .rx_overflow(rx_overflow), .pad_in(pad_in), .pad_out(pad_out), .pad_oe(pad_oe),
      .only_out(only_out), .only_in(only_in)
  );

  reg ready = 0;
  always @(posedge clk) ready <= 1;
  always @(*) assume (ready || !rst_n);

  // Ports of the units and registers of the chip, joined by name when the design is flattened.""")
for name, width in joined.items():
    print(f"  (* hierconn *) wire {f'[{width - 1}:0] ' if width > 1 else ''}\\{name} ;")
print("\n  // What the host last wrote.")
for a in sorted(regs):
    print(f"  reg [7:0] r{a:03x};")
print("  reg [10:0] last_addr;\n  reg [7:0] last_data;\n  always @(posedge clk)\n    if (!rst_n) begin\n      {last_addr, last_data} <= 0;")
for a in sorted(regs):
    print(f"      r{a:03x} <= 0;")
print("    end else if (cfg_we) begin\n      last_addr <= cfg_addr;\n      last_data <= cfg_data;")
for a in sorted(regs):
    print(f"      if (cfg_addr == {a}) r{a:03x} <= cfg_data;")
print("    end\n\n  reg [8:0] cross;\n  reg [6:0] outs;\n  reg [5:0] overflow;\n  always @(posedge clk) begin")
for line in model:
    print(f"    {line}")
print("  end\n\n  always @(*)\n    if (ready) begin")
print("      // The chip's registers hold what the host wrote.")
for line in settings:
    print(f"      `SETTINGS ({line});")
print("`ifndef PROVE_SETTINGS\n      // What comes a clock late.")
for line in late:
    print(f"      `LATE ({line});")
print("`endif\n`ifdef PROVE_WIRES\n      // Everything else follows from those at once.")
for line in wires:
    print(f"      assert ({line});")
print("`endif")
print(f"""    end

  // The proof is not empty: these can all happen.
  always @(posedge clk)
    if (ready && rst_n) begin
      cover ({at('cnt', 7, 'start')} && r10c == 5);
      cover ({at('tx', 0, 'push')} && {at('rx', 5, 'pop')} && !rx_pop[5]);
      cover (cross[8] && {at('glue', 0, 'in', 4)}[0]);
      cover ({at('fsm', 4, 'load')} && {at('fsm', 4, 'load_row', 16)} == 16'hA55A);
    end

endmodule""")
