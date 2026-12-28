"""Part B's draw of RULES.md: python3 trial/blind/draw.py"""
import hashlib
import json
import pathlib
import urllib.request

CHAIN = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"  # drand's default chain, a round every 30 s
ROUND = 6765446
FAILED = {"mlx90614", "z80"}

here = pathlib.Path(__file__).parent
saved = here / "round.json"
if not saved.exists():
    with urllib.request.urlopen(f"https://api.drand.sh/{CHAIN}/public/{ROUND}") as reply:
        saved.write_bytes(reply.read())
randomness = json.loads(saved.read_text())["randomness"]
lines = (here.parent / "ORDER.txt").read_text().split("\n")[2:]  # the first trial's order: a number and a name a line
names = [x.split()[1] for x in lines if x and x.split()[1] not in FAILED]
assert len(names) == 100, len(names)
order = sorted(names, key=lambda n: hashlib.sha256(f"{randomness}:blind:{n}".encode()).hexdigest())
print(f"round {ROUND}, randomness {randomness}")
for i, n in enumerate(order[:20], 1):
    print(f"{i:2}  {n}")
