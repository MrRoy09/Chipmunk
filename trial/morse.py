"""Morse code at 20 words a minute: the chip keys "cq de chipmunk 73". The wave player; the host works out the levels.

A dot is 60 ms. That is longer than a cell of the player can be, so the host sends 60 cells of 1 ms for each.
"""
import wave_config
import waves
from chipmunk import Config

CODE = dict(zip("cqdehipmunk73", "-.-. --.- -.. . .... .. .--. -- ..- -. -.- --... ...--".split()))
TEXT = "cq de chipmunk 73"
SCALE = 1000  # 7 seconds
c = Config()
wave_config.player(c, 60_000 // SCALE, rest=0)
units = [0] * 7
for word in TEXT.split():
    for letter in word:
        units += [u for sign in CODE[letter] for u in ([1] if sign == "." else [1, 1, 1]) + [0]] + [0] * 2
    units += [0] * 4
BENCH, FLAGS = "player", ["+low"]
FILES = {"bytes": waves.pack([u for u in units for _ in range(60)], 0)}
RATE = 10_000
DECODE, MORE, TAIL = "morse:data=0:timeunit=0.06", ["-A", "morse=word"], 0.5
WANT = [f"morse-1: {w}\n" for w in TEXT.split()[:-1]] + ["morse-1: 73"]
