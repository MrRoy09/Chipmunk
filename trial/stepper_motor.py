"""A stepper motor's driver: the chip makes 10 steps one way at 10000 a second and 5 back. test/stepper_config.py as it was."""
import stepper_config
from stepper_config import move

c = stepper_config.c
MOVES = [(10, 10000, True), (5, 5000, False)]
FILES = {"script": [n for steps, rate, way in MOVES for a, v in move(steps, rate, way) for n in (a, v)]}
RATE = 6_000_000
DECODE = "stepper_motor:step=0:dir=1"
WANT = [w for n in range(9) for w in ("10000 steps/s", f"{n + 1} steps")] + ["10 steps"] + [w for n in range(9, 5, -1) for w in ("5000 steps/s", f"{n} steps")]
