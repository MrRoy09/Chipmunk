"""The draw of trial/RULES.md. Run after the round is out: python3 trial/draw.py"""
import hashlib
import json
import pathlib
import sys
import urllib.request

CHAIN = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"  # drand's default chain, a round every 30 s
ROUND = 6756976
NOT_PROTOCOLS = {"counter", "guess_bitrate", "jitter", "timing", "signature", "ook_vis", "i2cdemux", "i2cfilter"}
DOES_NOT_LOAD = {"avr_pdi"}
SAMPLE = int(sys.argv[1]) if len(sys.argv) > 1 else 20  # the extension: 102

here = pathlib.Path(__file__).parent
saved = here / "round.json"
if not saved.exists():
    with urllib.request.urlopen(f"https://api.drand.sh/{CHAIN}/public/{ROUND}") as reply:
        saved.write_bytes(reply.read())
randomness = json.loads(saved.read_text())["randomness"]
names = [n for n in (here / "catalogue.txt").read_text().split() if n not in NOT_PROTOCOLS | DOES_NOT_LOAD]
order = sorted(names, key=lambda n: hashlib.sha256(f"{randomness}:{n}".encode()).hexdigest())
print(f"round {ROUND}, randomness {randomness}")
print(f"{len(names)} decoders; the sample, in order:")
for i, n in enumerate(order[:SAMPLE], 1):
    print(f"{i:2}  {n}")
