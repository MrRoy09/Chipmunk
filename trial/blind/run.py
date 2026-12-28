"""Run one case of the blind trial and let sigrok judge the wires. See BENCH.md.

  python run.py <test folder> <hand-in folder> [netlist] [bit | clock] [again]
  python run.py <test folder> ideal                      the test's own model of the near end, no chip

"netlist" takes the laid-out chip: NETLIST is its file, PDK_ROOT the kit. "bit" and "clock" are the two spoilt
runs. "again" judges the last record without simulating. Needs the Python of test/.venv, and Docker with
the image of the part: sigrok-cli:local (trial/Dockerfile) or sigrok-dev:71f4514 (trial/blind/Dockerfile);
SIGROK_SSH=user@machine uses the Docker of another machine.
"""
import fcntl
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parent.parent
sys.path.insert(0, str(here))
from bench import load  # noqa: E402

test_dir, hand_dir, flags = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3:]
ideal = hand_dir == "ideal"
kind = "ideal" if ideal else "netlist" if "netlist" in flags else "rtl"
spoil = next((f for f in flags if f in ("bit", "clock")), "")
name = test_dir.name
build = here / "build" / kind
runs = here / "build" / "runs" / "_".join(x for x in (name, kind, spoil) if x)
runs.mkdir(parents=True, exist_ok=True)
test = load(test_dir, "far")

if "again" not in flags:
    from cocotb_tools.runner import get_runner
    sources, defines = [here / "tb.v"], {"FUNCTIONAL": 1}
    ram = [root / "test/ihp_sram" / f for f in ("RM_IHPSG13_1P_64x16_c2.v", "RM_IHPSG13_1P_core_behavioral.v")]
    if kind == "rtl":
        chip = "cnt shr pin glue fifo fsm_ram crc block fabric host_port tt_um_mrroy09_chipmunk".split()
        sources += [root / "src" / f"{f}.sv" for f in chip] + ram
    elif kind == "netlist":
        cells = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
        sources += [cells / "sg13cmos5l_io/verilog/sg13cmos5l_io.v", *sorted(cells.glob("sg13cmos5l_stdcell/verilog/sg13cmos5l_udp.v")),
                    cells / "sg13cmos5l_stdcell/verilog/sg13cmos5l_stdcell.v", Path(os.environ["NETLIST"])] + ram
        defines |= {"GL_TEST": 1, "SIM": 1}
    else:
        defines |= {"IDEAL": 1}
    runner = get_runner("icarus")
    build.mkdir(parents=True, exist_ok=True)
    with open(build / "lock", "w") as lock:  # several runs may start at once
        fcntl.flock(lock, fcntl.LOCK_EX)
        runner.build(sources=sources, hdl_toplevel="tb", defines=defines, includes=[root / "src"], build_dir=build,
                     timescale=("1ns", "1ps"), log_file=runs / "build.log")
    (runs / "info.json").unlink(missing_ok=True)
    runner.test(test_module="bench", hdl_toplevel="tb", build_dir=build, test_dir=runs, results_xml=str(runs / "results.xml"),
                plusargs=[f"+rec={runs / 'rec.log'}"] + ["+half=9.584"] * (spoil == "clock"), log_file=runs / "sim.log",
                extra_env={"TEST": str(test_dir), "HAND": "" if ideal else str(Path(hand_dir).resolve()), "SPOIL": spoil,
                           "INFO": str(runs / "info.json"), "SCALE": os.environ.get("SCALE", "1")})
    if not (runs / "info.json").exists():
        sys.exit(f"verdict: FAIL, the run broke: see {runs / 'sim.log'}")

# The record, as samples of real time: only the test's wires, in the order of its WIRES.
info = json.loads((runs / "info.json").read_text())
scale, rate = info["scale"], test.RATE
bit = {"p": 0, "in": 8, "out": 13}
at_bit = [bit[p.rstrip("0123456789")] + int(p[-1]) for p in (info["where"][n] for n in test.WIRES)]
step = 1e9 / rate / scale  # ns of simulation per sample
samples, at, value, last = bytearray(), 0, None, 0.0
for line in (runs / "rec.log").read_text().split("\n"):
    if line:
        t, v = line.split()
        v = "".join(v[19 - b] for b in reversed(at_bit))
        if value is None and re.search("[xz]", v):
            continue  # before the reset has given everything a value
        v = int(re.sub("[xz]", "1", v), 2)
        if v == value:
            continue  # a wire that is not the test's moved
        upto = round(float(t) / step) if value is not None else 0
        samples += bytes([value or 0]) * (upto - at)
        if value is not None:
            last = float(t)
        at, value = max(at, upto), v
samples += bytes([value]) * round(rate * getattr(test, "TAIL", 0.001))
if getattr(test, "CUT", False):  # the record starts one sample before the first change
    samples = samples[len(samples) - len(samples.lstrip(samples[:1])) - 1:]
span = max(0.0, last * scale / 1e9 - info["start"])  # real seconds from the host's start to the last change

old = set((here.parent / "catalogue.txt").read_text().split())
image = "sigrok-cli:local" if all(d.split(":")[0] in old for d in test.DECODE.split(",")) else "sigrok-dev:71f4514"
raw = ["-I", f"binary:numchannels=8:samplerate={rate}", "-i", "/tmp/w.bin"]
sr = getattr(test, "SR", False)  # a decoder that asks for the sample rate before raw samples give it
first_cmd = f"sigrok-cli {' '.join(raw)} -O srzip -o /tmp/w.sr && " if sr else ""
cmd = ["docker", "run", "--rm", "-i", "--network", "none", image, "sh", "-c", f'cat > /tmp/w.bin; {first_cmd}exec timeout 300 sigrok-cli "$@"', "sh",
       *(["-i", "/tmp/w.sr"] if sr else raw), "-P", test.DECODE.format(**{n: i for i, n in enumerate(test.WIRES)}), *getattr(test, "MORE", [])]
if os.environ.get("SIGROK_SSH"):
    cmd = ["ssh", os.environ["SIGROK_SSH"], shlex.join(cmd)]
out = subprocess.run(cmd, input=bytes(samples), capture_output=True)
text, err = out.stdout.decode(errors="replace"), out.stderr.decode(errors="replace")
if out.returncode in (125, 255):  # Docker or ssh, not sigrok
    sys.exit(f"no verdict, the judge did not run: {err[-300:]}")
(runs / "sigrok.txt").write_text(text)
lines = [x for x in text.split("\n") if x]
print(f"{name}, {kind}{', spoilt: ' + spoil if spoil else ''}: {len(samples)} samples at {rate} Hz on {image}"
      + (f", times scaled by {scale}" if scale != 1 else "") + f"; the last wire moved {span * 1e3:.3f} ms after the host began")
show = next((int(f) for f in flags if f.isdigit()), 40)
print("\n".join(lines[:show]))

bad = [x for x in lines if re.search(r"error|warning|invalid|unknown", x, re.I) and x not in getattr(test, "ALLOW", [])]
rest, missing = text, []
for want in test.WANT:
    i = rest.find(want)
    if i < 0:
        missing.append(want)
    else:
        rest = rest[i + len(want):]
if hasattr(test, "LAST") and (not lines or test.LAST not in lines[-1]):
    missing.append(f"{test.LAST} as the last line")
reasons = []
if missing:
    reasons.append(f"sigrok does not show {missing[:6]}{' and more' if len(missing) > 6 else ''}")
if bad:
    reasons.append(f"sigrok complains: {bad[:3]}")
if out.returncode:
    reasons.append(f"sigrok ended with {out.returncode}: {err[-300:]}")
if "srd:" in err:  # a decoder that crashes still ends with 0
    reasons.append(f"a decoder broke: {err[-300:]}")
sigrok_ok = not reasons
for who, what in info["objections"].items():
    reasons.append(f"the {who} objected: {what}")
if scale != 1 and span <= 0.020:
    reasons.append(f"times scaled by {scale}, but all was over {span * 1e3:.1f} ms after the host began")
notes = [f"settings written {info['sets_after_start']} times after the start"] * bool(info["sets_after_start"])
notes += ["the test's TIME ran out"] * bool(info.get("limit"))
if spoil:  # a spoilt run must be refused by sigrok
    own = spoil == "clock" and getattr(test, "OWN_CLOCK", False)
    print(f"verdict: {'REFUSED' if not sigrok_ok else 'ACCEPTED, own clock' if own else 'ACCEPTED, so the pass is weak'}" + (f" (bit {info['bit']} of the message)" if spoil == "bit" else "")
          + "".join(f"\n  {r}" for r in reasons + notes))
    sys.exit(0)
print(f"verdict: {'FAIL' if reasons else 'PASS'}" + ("" if reasons else f" ({len(test.WANT)} things found in order, {len(lines)} lines, no complaint)")
      + "".join(f"\n  {r}" for r in reasons + notes))
sys.exit(1 if reasons else 0)
