"""HDMI-CEC: the chip is a player that sends two messages; the testbench is the TV.

The repository's wave player (open drain) and waves.cec() as they were, at real speed: a cell is
0.1 ms. The first message is for the TV, which pulls each acknowledge bit low; the second is for
all, which nobody pulls. Between them the wire rests for 17.6 ms (the standard asks 16.8).
"""
import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, waves.CEC_CELL, rest=1, open_drain=1)
VIEW_ON, STANDBY = [0x40, 0x04], [0x4F, 0x36]  # from player 1 (4) to the TV (0), then to all (15)
FILES = {"bytes": waves.pack(waves.cec(VIEW_ON) + [1] * 176 + waves.cec(STANDBY), 1)}
BENCH = "cec"
RATE = 200_000
TAIL = 0.02
DECODE = "cec:cec=0"
WANT = ["ST", "0x40", "EOM=N", "ACK", "0x04", "EOM=Y", "ACK", "40:04", "HDR: Playback_1, TV | OPC: IMAGE_VIEW_ON | R: ACK",
        "ST", "0x4f", "EOM=N", "ACK", "0x36", "EOM=Y", "ACK", "4f:36", "HDR: Playback_1, Broadcast | OPC: STANDBY | R: ACK"]
