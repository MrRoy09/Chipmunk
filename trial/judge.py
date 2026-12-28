"""Run one protocol of the trial and let sigrok judge the wires: python3 trial/judge.py <name> [lines to show] [again]

"again" skips the simulation and judges the wires recorded last time.

trial/<name>.py gives:
  c          the settings (a chipmunk.Config)
  RATE       samples a second for sigrok, of real time
  DECODE     sigrok-cli's -P argument; wire n of the testbench's `watch` is channel n
  WANT       strings that sigrok's output must contain, in this order
  LAST       optional: a string that sigrok's last line must contain
  FILES      optional: {tag: numbers}, each written to a file that the testbench gets as +tag=
  SCALE      optional: every time in the settings was divided by this (RULES.md, slow protocols)
  BENCH      optional: the testbench, if not <name>
  TAIL       optional: seconds of the last state to add at the end, 0.001 if not given
  FLAGS      optional: more arguments for the testbench, such as "+go"
  MORE       optional: more arguments for sigrok-cli, such as "-A", "decoder" to show only one decoder
  SR         optional: true if the decoder asks for the sample rate before raw samples give it (a crash):
             the same samples then go in as a .sr file, sigrok's own kind
  ALLOW      optional: lines of sigrok's that look like complaints and are not
  WIRES      optional: how many wires the testbench records, 8 if not given (16 for GPIB)
  CUT        optional: start the record one sample before the first change (8 wires only)
trial/<BENCH>_tb.sv is the testbench; it includes trial/wires.svh, which records the wires.
sigrok runs in a Docker image, made once: docker build -t sigrok-cli:local - < trial/Dockerfile
"""
import importlib
import pathlib
import re
import subprocess
import sys

here = pathlib.Path(__file__).parent
root = here.parent
sys.path[:0] = [str(here), str(root / "host"), str(root / "test")]
name = sys.argv[1]
spec = importlib.import_module(name)
build = here / "build"
build.mkdir(exist_ok=True)

if "again" not in sys.argv:
    (build / f"{name}.hex").write_text("".join(f"{a:03x}{b:02x}\n" for a, b in spec.c.writes()))
    sources = [f"src/{f}" for f in "cnt.sv shr.sv pin.sv glue.sv fifo.sv fsm_ram.sv crc.sv block.sv fabric.sv".split()]
    sources += ["test/ihp_sram/RM_IHPSG13_1P_64x16_c2.v", "test/ihp_sram/RM_IHPSG13_1P_core_behavioral.v"]
    bench = getattr(spec, "BENCH", name)
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-I", "test", "-I", "trial", "-s", f"{bench}_tb",
                    "-o", str(build / f"{name}_tb"), *sources, f"trial/{bench}_tb.sv"], cwd=root, check=True)
    more = []
    for tag, numbers in getattr(spec, "FILES", {}).items():  # what the testbench's host pushes
        (build / f"{name}.{tag}").write_text("".join(f"{n:x}\n" for n in numbers))
        more.append(f"+{tag}={build / name}.{tag}")
    subprocess.run(["vvp", "-n", str(build / f"{name}_tb"), f"+cfg={build / name}.hex", f"+rec={build / name}.log", *more,
                    *getattr(spec, "FLAGS", [])],
                   cwd=root, check=True, timeout=3600)  # a testbench that waits for ever; the longest takes 8 minutes

# The record, as samples of real time.
scale = getattr(spec, "SCALE", 1)
step = 1e9 / spec.RATE / scale  # ns of simulation per sample
wires = getattr(spec, "WIRES", 8)
unit = wires // 8  # bytes a sample
samples, at, value = bytearray(), 0, None
for line in (build / f"{name}.log").read_text().split("\n"):
    if line:
        t, v = line.split()
        if value is None and re.search("[xz]", v):
            continue  # the simulator's first instant, before anything has a value: the record starts after it
        upto = round(float(t) / step) if value is not None else 0
        samples += (value or 0).to_bytes(unit, "little") * (upto - at)
        at, value = max(at, upto), int(re.sub('[xz]', '1', v), 2)  # later, a wire nothing drives is pulled up
samples += value.to_bytes(unit, "little") * round(spec.RATE * getattr(spec, "TAIL", 0.001))  # more of the last state
if getattr(spec, "CUT", False):  # the record starts one sample before the first change
    samples = samples[len(samples) - len(samples.lstrip(samples[:1])) - 1:]
(build / f"{name}.bin").write_bytes(samples)

# The samples go in through stdin: Docker need not see this folder.
raw = ["-I", f"binary:numchannels={wires}:samplerate={spec.RATE}", "-i", "/tmp/w.bin"]
sr = getattr(spec, "SR", False)
first = f"sigrok-cli {' '.join(raw)} -O srzip -o /tmp/w.sr && " if sr else ""
out = subprocess.run(["docker", "run", "--rm", "-i", "sigrok-cli:local", "sh", "-c", f'cat > /tmp/w.bin; {first}exec timeout 120 sigrok-cli "$@"', "sh",
                      *(["-i", "/tmp/w.sr"] if sr else raw),
                      "-P", spec.DECODE, *getattr(spec, "MORE", [])], input=bytes(samples), capture_output=True)
out.stdout, out.stderr = out.stdout.decode(errors="replace"), out.stderr.decode(errors="replace")
lines = [x for x in out.stdout.split("\n") if x]
(build / f"{name}.sigrok").write_text(out.stdout)
print(f"{len(samples) // unit} samples at {spec.RATE} Hz" + (f", times scaled by {scale}" if scale != 1 else ""))
print("\n".join(lines[:int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 40]))
bad = [x for x in lines if re.search(r"error|warning|invalid|unknown", x, re.I) and x not in getattr(spec, "ALLOW", [])]
text, missing = out.stdout, []
for want in spec.WANT:
    i = text.find(want)
    if i < 0:
        missing.append(want)
    else:
        text = text[i + len(want):]
if hasattr(spec, "LAST") and spec.LAST not in lines[-1]:
    missing.append(f"{spec.LAST} as the last line")
if missing or bad or out.returncode or "srd:" in out.stderr:  # a decoder that crashes still ends with 0
    sys.exit(f"sigrok: FAIL\n  missing: {missing}\n  complaints: {bad[:5]}\n{out.stderr[-400:]}")
print(f"sigrok: PASS ({len(spec.WANT)} things found in order, {len(lines)} lines, no complaint)")
