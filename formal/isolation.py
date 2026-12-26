#!/usr/bin/env python3
"""Writes isolation_formal.sv: protocols on the chip cannot disturb each other.

Take any set of units, "ours", and call the rest strangers. Two copies of the whole fabric run side by
side. Our units have the same settings, pads and host traffic in both. The strangers may differ in
everything, at any time: settings, tables, pads, bytes, and what the host writes to them while we run. Then
our units do the same in both copies on every clock, for ever: every register, every pad, every byte. With
idle strangers in one copy, this says that a protocol does next to others what it does alone.

The set is left open, so one proof covers every way to share out the units, and every protocol. What
it asks of the host is below, marked with `RULE. In short:
  listen   our units choose signals of our units or constants. An input that a GLUE's table ignores does not count.
           Only asked while our block runs, so settings may arrive in any order before the start.
  link     no stranger's link takes bytes from our RX FIFOs, and ours take from our own
  run      the strangers in a block share its run bit: starting or stopping it for them does it to us
  row      the host writes the two bytes of a row of our FSMs one after the other
  same     what "the same settings, pads and host traffic" means
  table    our FSMs' memory blocks hold the same when the reset ends; reset does not clear them
The FSMs' memory blocks are replaced by one thing they promise: two that held the same and have been used in
the same way show the same after a read. ram_pair_formal.sv proves that of the kit's model.

Which signal a select value means, and which registers a unit has, comes from host/chipmunk.py.
Not covered: the time the host needs to serve several protocols through one SPI port, and anything electrical.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host"))
import chipmunk as cm

COUNT = {kind: sum(n) for kind, n in cm.UNITS.items()}
UNITS = [(kind, n) for kind in COUNT for n in range(COUNT[kind])] + [("crc", 0)]
PLACE = {u: i for i, u in enumerate(UNITS)}
joined = {}
rules, keeps, shows = [], [], []


def block(kind, n):
    return 0 if kind == "crc" else cm.locate(kind, n)[0]


def ours(kind, n):
    return f"ours[{PLACE[kind, n]}]"


def at(copy, kind, n, name, width=1):
    """A register or wire inside a unit. kind may also be tx or rx, for the FIFOs of an SHR."""
    if kind == "crc":
        path = f"{copy}.u_crc.{name}"
    else:
        b, i = cm.locate("shr" if kind in ("tx", "rx") else kind, n)
        cell = {"tx": f"g_shr[{i}].tx", "rx": f"g_shr[{i}].rx", "fsm": f"g_fsm[{i}].g_have.u",
                "pin": f"g_pin[{i}].g_have.u", "in": f"g_in[{i}].g_have.u"}.get(kind, f"g_{kind}[{i}].u")
        path = f"{copy}.g_block[{b}].u.{cell}.{name}"
    return join(path, width)


def join(path, width):
    assert joined.setdefault(path, width) == width, path
    return f"\\{path} "


def byte(copy, addr):
    """A register byte, as the chip holds it."""
    if addr < cm.RUN:
        return join(f"{copy}.g_block[{addr >> 8}].u.cfg", 8 * 0xCB) + f"[{8 * (addr & 0xFF)}+:8]"
    sel = 6 * (addr - cm.CRC - 3)
    return join(f"{copy}.crc_sel", 24) + f"[{sel}+:6]"


def same(expr, *args):
    return f"{expr('one', *args)} == {expr('two', *args)}"


def rule(name, what):
    rules.append((name, what))


def keep(kind, n, what):
    keeps.append((kind, f"!{ours(kind, n)} || ({what})"))


def runs(b):
    return join("one.run", 3) + f"[{b}]"


# ---- RULE listen: what our units choose ----
NAMES = (["1", "crc", "crczero"]
         + [f"{kind}{n}" for kind in ("glue", "cnt", "shr", "cross") for n in range(COUNT[kind])]
         + [f"{kind}{n}" for kind in cm.LANE for n in range(COUNT["shr"])]
         + [f"{unit}{n}.{kind}" for unit in ("pin", "in") for n in range(COUNT[unit]) for kind in ("level", "rise", "fall")]
         + [f"fsm{n}.{k}" for n in range(COUNT["fsm"]) for k in range(4)])


def owner(name):
    kind, unit, n, _ = cm.parse(name)
    return (unit, n) if unit else ("crc", 0)


def strange(select, offers):
    """The select picks a signal of a stranger. offers: value -> name"""
    return " || ".join(f"({select} == {v} && !{ours(*owner(name))})" for v, name in offers.items() if name != "1") or "0"


def offered(port, unit, b):
    found = {}
    for name in NAMES:
        try:
            found[cm.Config()._local(port, unit, b, name)] = name
        except ValueError:
            pass
    return found


PORTS = {"cnt": {4: "cnt.start", 5: "cnt.en"}, "shr": {1: "shr.load", 2: "shr.shift", 3: "shr.din", 4: "shr.push"},
         "pin": {1: "pin.out", 2: "pin.oe"}, "out": {0: "pin.out"}, "cross": {0: "cross"},
         "crc": {3: "crc.clear", 4: "crc.en", 5: "crc.send", 6: "crc.din"}}
for (kind, n) in UNITS:
    b = block(kind, n)
    base = cm.CRC if kind == "crc" else None if kind == "in" else cm.address(kind, n)
    # The CRC is heard in all blocks, so it is asked while any of ours runs.
    when = f"{ours(kind, n)} && " + ("|(\\one.run & touched)" if kind == "crc" else runs(b))
    for offset, port in PORTS.get(kind, {}).items():
        select = f"six({byte('one', base + offset)})"
        rule("listen", f"!({when} && ({strange(select, offered(port, n, b))}))")
    if kind == "fsm":
        everything = offered("fsm.in", n, b)
        for k in range(8):
            mine = {v: name for v, name in everything.items() if k in cm.fsm_reach(v)}
            select = f"six({byte('one', base + k)})"
            rule("listen", f"!({when} && ({strange(select, mine)}))")
    if kind == "glue":
        heard = {}
        for name in NAMES:
            try:
                heard[cm.signal(b, name)] = name
            except ValueError:
                pass
        lut = join(f"one.g_block[{b}].u.cfg", 8 * 0xCB) + f"[{8 * (base & 0xFF)}+:16]"
        for k in range(4):
            mine = {cm.glue_select(k, i): name for i, name in heard.items() if k in cm.glue_reach(i)}
            select = f"five({byte('one', base + 2 + k)})"
            rule("listen", f"!({when} && uses{k}({lut}) && ({strange(select, mine)}))")

# ---- RULE link ----
LANES = range(COUNT["shr"])
for copy in "one", "two":
    for s in LANES:
        head = byte(copy, cm.address("shr", s))
        for r in LANES:
            linked = f"({head} & 8'h74) == {4 | r << 4}"
            rule("link", f"!({linked}) || {ours('shr', s)} == {ours('shr', r)}")

# ---- RULE run, row, same ----
for b in range(3):
    after = lambda c: f"(we_{c} && addr_{c} == {cm.RUN} ? data_{c}[{b}] : " + join(f"{c}.run", 3) + f"[{b}])"
    rule("run", f"!touched[{b}] || {same(after)}")
rule("same", "!(we_one && mine(addr_one) || we_two && mine(addr_two)) || "
             "(we_one && we_two && addr_one == addr_two && data_one == data_two)")
rule("row", "!(we_one && mine(addr_one) && addr_one[10] && addr_one[0]) || high_one == high_two")
for s in LANES:
    for port in "go", "tx_push", "tx_clear", "rx_pop", "rx_clear":
        rule("same", f"!{ours('shr', s)} || {port}_one[{s}] == {port}_two[{s}]")
    rule("same", f"!({ours('shr', s)} && tx_push_one[{s}]) || tx_data_one == tx_data_two")
for p in range(COUNT["pin"]):
    rule("same", f"!{ours('pin', p)} || pad_in_one[{p}] == pad_in_two[{p}]")
for i in range(COUNT["in"]):
    rule("same", f"!{ours('in', i)} || only_in_one[{i}] == only_in_two[{i}]")

# ---- what stays the same: every register of our units ----
for kind, n in UNITS:
    b = block(kind, n)
    if kind == "crc":
        for name, width in ("poly", 16), ("ones", 1), ("invert", 1), ("crc_sel", 24):
            keep(kind, n, same(lambda c: join(f"{c}.{name}", width)))
    elif kind != "in":
        base = cm.address(kind, n)
        cfg = lambda c: join(f"{c}.g_block[{b}].u.cfg", 8 * 0xCB) + f"[{8 * (base & 0xFF)}+:{8 * cm.SIZE[kind]}]"
        keep(kind, n, same(cfg))
    for name, width in {"cnt": [("count", 16)], "glue": [("y", 1)], "shr": [("bits", 8), ("lead", 1)],
                        "fsm": [("addr", 6), ("live", 1)], "crc": [("state", 16)],
                        "pin": [("sync1", 1), ("sync2", 1), ("previous", 1), ("pad_oe", 1)],
                        "in": [("sync1", 1), ("sync2", 1), ("previous", 1)]}.get(kind, []):
        keep(kind, n, same(at, kind, n, name, width))
    if kind == "pin":  # a pad that is let go may show anything on the wire that says what it would drive
        keep(kind, n, f"!{at('one', kind, n, 'pad_oe')} || {same(at, kind, n, 'pad_out')}")
    if kind in ("out", "cross"):
        i = cm.locate(kind, n)[1]
        name = {"out": "out_pad", "cross": "cross_out"}[kind]
        keep(kind, n, same(lambda c: join(f"{c}.g_block[{b}].u.{name}", cm.UNITS[kind][b]) + f"[{i}]"))
    if kind == "shr":
        i = cm.locate(kind, n)[1]
        keep(kind, n, same(lambda c: join(f"{c}.g_block[{b}].u.rx_overflow", 2) + f"[{i}]"))
        for fifo in "tx", "rx":
            for name in "wr", "rd":
                keep(kind, n, same(at, fifo, n, name, 4))
            wr, rd = at("one", fifo, n, "wr", 4), at("one", fifo, n, "rd", 4)
            keep(kind, n, f"four({wr} - {rd}) <= 8")
            for j in range(8):  # the bytes that wait; the rest of the memory is what was there at power-up
                keep(kind, n, f"!(three({j} - {rd}) < four({wr} - {rd})) || {same(at, fifo, n, f'mem[{j}]', 8)}")
    if kind == "fsm":
        keep(kind, n, f"alike[{n}] && (!{at('one', kind, n, 'live')} || read[{n}])")
for b in range(3):
    keeps.append(("run", f"!touched[{b}] || {runs(b)} == {join('two.run', 3)}[{b}]"))
for c in "one", "two":
    keeps.append(("run", f"{join(f'{c}.row_hi', 8)} == high_{c}"))


# ---- what the outside sees of ours: follows from the registers ----
def show(kind, n, what):
    shows.append(f"!{ours(kind, n)} || ({what})")


for s in LANES:
    for port in "tx_empty", "tx_full", "rx_empty", "rx_full", "rx_overflow":
        show("shr", s, f"{port}_one[{s}] == {port}_two[{s}]")
    show("shr", s, f"rx_empty_one[{s}] || rx_data_one[{8 * s}+:8] == rx_data_two[{8 * s}+:8]")
for p in range(COUNT["pin"]):
    show("pin", p, f"pad_oe_one[{p}] == pad_oe_two[{p}] && (!pad_oe_one[{p}] || pad_out_one[{p}] == pad_out_two[{p}])")
for o in range(COUNT["out"]):
    show("out", o, f"only_out_one[{o}] == only_out_two[{o}]")

# ---- the memory blocks ----
memory = []
for f in range(COUNT["fsm"]):
    ram = lambda c, name, width=1: at(c, "fsm", f, f"ram.{name}", width)
    pair = lambda name, width=1: f"{ram('one', name, width)} == {ram('two', name, width)}"
    memory.append((f, f"{pair('A_MEN')} && {pair('A_WEN')} && {pair('A_REN')} && (!{ram('one', 'A_MEN')} || {pair('A_ADDR', 6)}) && "
                      f"(!({ram('one', 'A_MEN')} && {ram('one', 'A_WEN')}) || {pair('A_DIN', 16)})", pair("A_DOUT", 16)))

# ---- print ----
INPUTS = [("we", 1), ("addr", 11), ("data", 8), ("go", 6), ("tx_data", 8), ("tx_push", 6), ("tx_clear", 6), ("rx_pop", 6),
          ("rx_clear", 6), ("pad_in", 8), ("only_in", 5)]
OUTPUTS = [("tx_empty", 6), ("tx_full", 6), ("rx_data", 48), ("rx_empty", 6), ("rx_full", 6), ("rx_overflow", 6),
           ("pad_out", 8), ("pad_oe", 8), ("only_out", 7)]
PORT = {"we": "cfg_we", "addr": "cfg_addr", "data": "cfg_data"}
size = lambda w: f"[{w - 1}:0] " if w > 1 else ""

print("""// Made by formal/isolation.py, which says what this shows. Do not edit.
`default_nettype none

// In place of the kit's memory block: any answer at any time. The harness says when two of them agree.
module RM_IHPSG13_1P_64x16_c2 (
    input wire A_CLK, input wire A_MEN, input wire A_WEN, input wire A_REN, input wire [5:0] A_ADDR,
    input wire [15:0] A_DIN, input wire A_DLY, output wire [15:0] A_DOUT
);
  (* anyseq *) reg [15:0] answer;
  assign A_DOUT = answer;
endmodule

module isolation_formal (""")
print(",\n".join(["    input wire clk", "    input wire rst_n"] + [f"    input wire {size(w)}{name}_{c}" for c in ("one", "two") for name, w in INPUTS]))
print(");")
for c in "one", "two":
    for name, w in OUTPUTS:
        print(f"  wire {size(w)}{name}_{c};")
    print(f"  fabric {c} (.clk(clk), .rst_n(rst_n), " + ", ".join(f".{PORT.get(name, name)}({name}_{c})" for name, _ in INPUTS + OUTPUTS) + ");")
print("\n  // Registers of the chip, joined by name when the design is flattened.")
for path, width in joined.items():
    print(f"  (* hierconn *) wire {size(width)}\\{path} ;")
print(f"\n  (* anyconst *) reg [{len(UNITS) - 1}:0] ours;")
print("  //", ", ".join(f"{kind} from {PLACE[kind, 0]}" for kind in [*COUNT, "crc"]))
for b in range(3):
    print(f"  wire touch{b} = " + " || ".join(ours(*u) for u in UNITS if block(*u) == b) + ";")
print("""  wire [2:0] touched = {touch2, touch1, touch0};

  function [5:0] six(input [7:0] x); six = x[5:0]; endfunction
  function [4:0] five(input [7:0] x); five = x[4:0]; endfunction
  function [3:0] four(input [3:0] x); four = x; endfunction
  function [2:0] three(input [3:0] x); three = x[2:0]; endfunction
  // Does a table's answer ever depend on input k?""")
for k in range(4):
    print(f"  function uses{k}(input [15:0] lut); uses{k} = "
          + " || ".join(f"lut[{v}] != lut[{v | 1 << k}]" for v in range(16) if not v >> k & 1) + "; endfunction")
print("\n  // A register or a table row of ours.\n  function mine(input [10:0] a);\n    mine =")
terms = []
for kind, n in UNITS:
    if kind == "in":
        continue
    lo, length = (cm.CRC, 7) if kind == "crc" else (cm.address(kind, n), cm.SIZE[kind])
    terms.append(f"({ours(kind, n)} && a >= {lo} && a < {lo + length})")
    if kind == "fsm":
        terms.append(f"({ours(kind, n)} && a >= {cm.rows_address(n)} && a < {cm.rows_address(n) + 128})")
print("      " + " ||\n      ".join(terms) + ";\n  endfunction")
print(f"""
  reg ready = 0;
  always @(posedge clk) ready <= 1;

  // The last high byte of a row that the host wrote, to whichever FSM.
  reg [7:0] high_one, high_two;
  reg [{COUNT['fsm'] - 1}:0] alike;  // FSM f's memory blocks have been used in the same way since the first reset
  reg [{COUNT['fsm'] - 1}:0] read;   // and there was a read
  always @(posedge clk) begin""")
for c in "one", "two":
    print(f"    if (!rst_n) high_{c} <= 0; else if (we_{c} && addr_{c}[10] && !addr_{c}[0]) high_{c} <= data_{c};")
for f, used, _ in memory:
    print(f"    alike[{f}] <= !ready || (alike[{f}] && {used});")
    print(f"    read[{f}] <= ready && (read[{f}] || ({at('one', 'fsm', f, 'ram.A_MEN')} && {at('one', 'fsm', f, 'ram.A_REN')}));")
print("  end\n\n  always @(*) begin\n    assume (ready || !rst_n);\n    if (ready) begin")
for f, _, answer in memory:
    print(f"`ifndef NO_table\n      assume (!(alike[{f}] && read[{f}]) || {answer});\n`endif")
for name, what in rules:
    print(f"`ifndef NO_{name}\n      assume ({what});  // RULE {name}\n`endif")
print("    end\n  end\n\n  always @(*)\n    if (ready) begin\n      // Every register of ours is the same in both.")
for kind, what in keeps:
    print(f"      assert ({what});  // {kind}")
print("      // So is all that the outside sees of ours.")
for what in shows:
    print(f"      assert ({what});")
print("    end")

# The proof is not empty: a protocol of ours works while strangers do different things.
print(f"""
`ifdef COVER
  wire busy = ready && rst_n && {ours('cnt', 1)} && {ours('glue', 2)} && {ours('pin', 0)} && !{ours('pin', 1)} && !{ours('glue', 5)};
  reg moved = 0;
  always @(posedge clk) begin
    moved <= ready && rst_n && pad_oe_one[0] && pad_out_one[0];
    cover (busy && moved && pad_oe_one[0] && !pad_out_one[0] && pad_oe_one[1] != pad_oe_two[1]);
    cover (busy && pad_oe_one[0] && we_one && !we_two);
  end
`endif
endmodule""")
