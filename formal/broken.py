#!/usr/bin/env python3
"""Do the proofs notice a bug? Breaks each unit, and the wiring, in several ways; each must fail.

Units: the ties to the unit's own registers are taken out first, so what fails is a promise, within the
few clocks searched from reset. The unit as it is must pass the same search.
Wiring: the proofs of wiring.sby as they are, one of which must find an assertion that does not hold.
Works on a copy. `make formal-broken` runs it in the hdlc/formal container; it needs sby, yices and
boolector: python3 formal/broken.py [unit or wiring ...]
"""
import re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# unit: clocks to search, then (what is wrong, text in src/<unit>.sv, what it becomes)
BROKEN = {
    "cnt": (6, [
        ("tick not gated by en", "tick = en && at_period", "tick = at_period"),
        ("en wins over start", "else if (start) count", "else if (start && !en) count"),
        ("wraps to 1", "at_period ? '0", "at_period ? 16'd1"),
        (">= instead of ==", "count == period", "count >= period"),
        ("reset forgotten", "if (!rst_n)     count", "if (1'b0)       count"),
        ("counts without en", "else if (en)    count", "else            count"),
        ("top bit not compared", "count == period", "count[14:0] == period[14:0]"),
        ("starts one too far", "count <= start_value", "count <= start_value + 1'b1"),
    ]),
    "fifo": (12, [
        ("push not refused when full", "if (push && !full) wr", "if (push) wr"),
        ("byte written when full", "always_ff @(posedge clk) if (push && !full)", "always_ff @(posedge clk) if (push)"),
        ("pop not refused when empty", "if (pop && !empty)", "if (pop)"),
        ("full one early", "wr == {~rd[AW], rd[AW-1:0]}", "(wr - rd) >= 7"),
        ("push wins over clear", "!rst_n || clear", "!rst_n || (clear && !push)"),
        ("clear keeps rd", "rd <= '0;", "if (!rst_n) rd <= '0;"),
        ("shows the next byte", "mem[rd[AW-1:0]]", "mem[rd[AW-1:0] + 1'b1]"),
        ("last place not used", "mem[wr[AW-1:0]] <=", "mem[wr[AW-1:0] == 7 ? 0 : wr[AW-1:0]] <="),
        ("no pop while a push is refused", "if (pop && !empty)", "if (pop && !empty && !(push && full))"),
    ]),
    "shr": (11, [
        ("shift wins over load", "else if (load) begin", "else if (load && !shift) begin"),
        ("data_out takes din during a load", "shift && !load ? shifted", "shift ? shifted"),
        ("data_out one clock late", "shift && !load ? shifted : bits", "bits"),
        ("directions swapped", "exit_bit = lsb_first ?", "exit_bit = !lsb_first ?"),
        ("empty load gives data_in", "empty ? 8'hFF : data_in", "data_in"),
        ("empty load sends a start bit", "lead <= empty", "lead <= 1'b0"),
        ("no start bit", "lead <= empty", "lead <= 1'b1"),
        ("resets to 0", "bits <= '1", "bits <= '0"),
        ("lead takes din", "lead <= exit_bit", "lead <= din"),
        ("0 comes in at the end", "{bits[6:0], din}", "{bits[6:0], 1'b0}"),
        ("match sees the shifted byte", "((bits ^ match_value)", "((data_out ^ match_value)"),
        ("match ignores the mask", "(bits ^ match_value) & match_mask", "(bits ^ match_value)"),
    ]),
    "pin": (6, [
        ("one flop less", "level = sync2", "level = sync1"),
        ("rise and fall swapped", "rise  = sync2 && !previous", "rise  = !sync2 && previous"),
        ("fall while low", "fall  = !sync2 && previous", "fall  = !sync2"),
        ("resets to 0", "{sync1, sync2, previous} <= '1", "{sync1, sync2, previous} <= '0"),
        ("drives a 1 in open drain", "oe && !(open_drain && out)", "oe"),
        ("pad_out 1 in open drain", "out && !open_drain", "out"),
        ("drives after reset", "pad_oe  <= 1'b0", "pad_oe  <= 1'b1"),
        ("oe ignored in open drain", "oe && !(open_drain && out)", "open_drain ? !out : oe"),
        ("hears itself while driving", "sync1    <= pad_in", "sync1    <= pad_oe ? pad_out : pad_in"),
    ]),
    "glue": (4, [
        ("inputs in reverse", "y <= lut[in]", "y <= lut[{in[0], in[1], in[2], in[3]}]"),
        ("resets to 1", "y <= 1'b0", "y <= 1'b1"),
        ("input 3 not wired", "y <= lut[in]", "y <= lut[{1'b0, in[2:0]}]"),
    ]),
    "crc": (7, [
        ("en wins over clear", "else if (clear) state", "else if (clear && !en) state"),
        ("1s below the CRC too", "ones ? used : '0", "ones ? '1 : '0"),
        ("always clears to 0", "ones ? used : '0", "'0"),
        ("din counts while sending", "!send && (state[15] ^ din)", "state[15] ^ din"),
        ("feedback without din", "state[15] ^ din)", "state[15])"),
        ("invert ignored", "state[15] ^ invert", "state[15]"),
        ("data inverted too", ": din;", ": din ^ invert;"),
        ("zero misses the top bit", "state == '0", "state[14:0] == '0"),
        ("polynomial's lowest bit lost", "feedback ? poly", "feedback ? poly & ~(poly & -poly)"),
        ("moves without en", "else if (en)    state", "else            state"),
        ("a bit shifted in", "{state[14:0], 1'b0}", "{state[14:0], din}"),
    ]),
    "fsm_ram": (6, [
        ("wait ignored", "!in[wait_sel]  ? addr", "1'b0 ? addr"),
        ("check inverted", "in[check_sel]  ?", "!in[check_sel] ?"),
        ("next row is two on", "addr + 6'd1", "addr + 6'd2"),
        ("stops at 63", "addr + 6'd1", "(&addr ? addr : addr + 6'd1)"),
        ("starts at row 1", "!live          ? 6'd0", "!live          ? 6'd1"),
        ("load writes during a run", "(!run && load)", "(load)"),
        ("out stays after a stop", "run && live ? row_out", "live ? row_out"),
        ("out in the first clock", "run && live ? row_out", "run ? row_out"),
        ("does not start again at 0", "!rst_n || !run) begin\n      addr <= '0;\n      live <= 1'b0;",
         "!rst_n || !run) begin\n      addr <= '0;\n      live <= live && rst_n;"),
        ("reads the row it is in", "run ? next : load_addr", "run ? addr : load_addr"),
        ("wait and check swapped", "assign {wait_sel, check_sel,", "assign {check_sel, wait_sel,"),
    ]),
}

# (what is wrong, file, text, what it becomes)
BLOCK, FABRIC, LIBRARY = "src/block.sv", "src/fabric.sv", "host/chipmunk.py"
WIRING = [
    ("start value from the wrong byte", BLOCK, ".start_value(cfg[8*(A+2)+:16])", ".start_value(cfg[8*(A+1)+:16])"),
    ("GLUE's second signal", BLOCK, "(k + 3 - q % 3) % 4", "(k + 6 - q % 3) % 4"),
    ("FSM's third signal", BLOCK, "(k + 5) % 8", "(k + 6) % 8"),
    ("rise and fall swapped", BLOCK, "level, fall, rise, go", "level, rise, fall, go"),
    ("odd counter hears its partner at another number", BLOCK, "<< (14 + c - 1)", "<< (14 + c)"),
    ("stopped units run on", BLOCK, "wire live_n = rst_n && run;", "wire live_n = rst_n;"),
    ("a stopped block takes bytes", BLOCK, "wire load = run && pick", "wire load = pick"),
    ("a stopped block drives pins", BLOCK, ".oe(run && pick", ".oe(pick"),
    ("stopping empties the TX FIFO", BLOCK, "fifo tx (.clk, .rst_n,", "fifo tx (.clk, .rst_n(live_n),"),
    ("overflow without a full FIFO", BLOCK, "else if (push && rx_full[i])", "else if (push)"),
    ("CROSS not off in a stopped block", BLOCK, "cross_out[x] <= live_n && in", "cross_out[x] <= in"),
    ("every PIN hears pad 0", BLOCK, ".pad_in(pin_in[p])", ".pad_in(pin_in[0])"),
    ("block 1 hears the others the wrong way round", FABRIC, "heard[1] = {sent[2], sent[0]}", "heard[1] = {sent[0], sent[2]}"),
    ("a link pushes into a full FIFO", FABRIC, " && !tx_full[s]", ""),
    ("a linked byte is not taken away", FABRIC, " | all_taken[2*b+:2]", ""),
    ("lane 5's link does not take the byte away", FABRIC, "taken[4] | taken[5]", "taken[4]"),
    ("row address one bit off", FABRIC, "cfg_addr[6:1]", "cfg_addr[5:0]"),
    ("row bytes swapped", FABRIC, "{row_hi, cfg_data}", "{cfg_data, row_hi}"),
    ("rows are written over settings", FABRIC, "cfg_addr[10:8] == 3'(b)", "cfg_addr[9:8] == 2'(b)"),
    ("all blocks run with block 0", FABRIC, ".run(run[b])", ".run(run[0])"),
    ("the CRC does not stop", FABRIC, ".rst_n(rst_n && run[0])", ".rst_n"),
    ("the library swaps rise and fall", LIBRARY, '"rise": 22, "fall": 28', '"rise": 28, "fall": 22'),
]


def copy(tmp):
    for part in "src", "formal", "host", "test/ihp_sram":
        shutil.copytree(ROOT / part, Path(tmp, part), ignore=shutil.ignore_patterns("units*_*", "wiring_*", "uart_tx"))


def prove_wiring(file, text):
    with tempfile.TemporaryDirectory() as tmp:
        copy(tmp)
        Path(tmp, file).write_text(text)
        here = Path(tmp, "formal")
        with open(here / "wiring_formal.sv", "w") as harness:
            subprocess.run([sys.executable, "wiring.py"], cwd=here, stdout=harness, check=True)
        for proof in "settings", "late", "wires":
            log = subprocess.run(["sby", "-f", "wiring.sby", proof], cwd=here, capture_output=True, text=True).stdout
            result = re.search(r"DONE \((\w+)", log).group(1)
            assert result != "ERROR", log
            if result != "PASS" and "Assert failed" in log:
                return "FAIL", [proof]
    return "PASS", []


def search(unit, depth, source):
    """Result of a bounded search on the promises, and the lines of the asserts that fail."""
    with tempfile.TemporaryDirectory() as tmp:
        copy(tmp)
        here = Path(tmp, "formal")
        Path(tmp, f"src/{unit}.sv").write_text(source)
        harness = here / f"{unit}_formal.sv"
        text = harness.read_text()
        harness.write_text(re.sub(r"\n *// Ties for the induction.*?\n    end\n", "\n    end\n", text, flags=re.S))
        assert unit == "glue" or harness.read_text() != text
        sby = here / "units.sby"
        sby.write_text(sby.read_text().replace("prove: mode prove\nprove: depth 3", f"prove: mode bmc\nprove: depth {depth}"))
        log = subprocess.run(["sby", "-f", "units.sby", unit], cwd=here, capture_output=True, text=True).stdout
    return re.search(r"DONE \((\w+)", log).group(1), sorted(set(re.findall(r"Assert failed in \w+: \S+?:(\d+)", log)))


jobs = []  # name, wanted, what to run
for unit in sys.argv[1:] or [*BROKEN, "wiring"]:
    if unit == "wiring":
        for name, file, old, new in WIRING:
            text = (ROOT / file).read_text()
            assert text.count(old) == 1, (name, text.count(old))
            jobs.append((f"wiring: {name}", "FAIL", prove_wiring, file, text.replace(old, new)))
        continue
    depth, bugs = BROKEN[unit]
    source = (ROOT / f"src/{unit}.sv").read_text()
    jobs.append((f"{unit}: (as it is)", "PASS", search, unit, depth, source))
    for name, old, new in bugs:
        assert source.count(old) == 1, (unit, name, source.count(old))
        jobs.append((f"{unit}: {name}", "FAIL", search, unit, depth, source.replace(old, new)))

bad = 0
with ThreadPoolExecutor(4) as pool:
    for (name, want, *_), (got, where) in zip(jobs, pool.map(lambda j: j[2](*j[3:]), jobs)):
        bad += got != want
        print(f"{'ok ' if got == want else 'BAD'} {name}: {got} {' '.join(where)}", flush=True)
print(f"{len(jobs) - bad} of {len(jobs)} as expected")
sys.exit(bad != 0)
