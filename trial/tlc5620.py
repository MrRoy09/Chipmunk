"""TLC5620, four 8-bit DACs: two set at once, then two more held back and let through together by LDAC.

LOAD is the chip select, high while the 11 bits go in (5 more before them, which the part drops); its
fall takes them. LDAC is the level on out0. The part takes data as the clock falls: mode 1.
"""
from spi_script import *  # noqa: F403

c, FLAGS = setup(half=40, mode=1, cs_high=1)


def dac(n, value, double=0):
    return send(*(n << 9 | double << 8 | value).to_bytes(2, "big"))


FILES = script(dac(0, 128), dac(1, 64, 1), TURN, dac(2, 255), dac(3, 32), TURN)
DECODE, MORE = "tlc5620:clk=0:data=1:load=2:ldac=4", ["-A", "tlc5620"]
WANT = ["DAC select: DACA", "Gain: x1", "DAC value: 128", "Falling edge on LOAD", "Setting DACA voltage to 1.65V",
        "DAC select: DACB", "Gain: x2", "DAC value: 64", "Setting DACB voltage to 1.65V", "DAC value: 255", "Setting DACC register value to 3.29V",
        "DAC value: 32", "Setting DACD register value to 0.41V", "Falling edge on LDAC",
        "Updating voltages: DACA=1.65V DACB=1.65V DACC=3.29V DACD=0.41V"]
