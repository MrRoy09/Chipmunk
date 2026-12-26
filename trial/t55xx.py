"""T5577 RFID tag: the chip is the reader. It writes the tag's settings, then a block of data, by switching its
125 kHz field off. As em4305.py: the wave player with a carrier, in cells of 8 field periods."""
import wave_config
import waves
from chipmunk import Config

c = Config()
wave_config.player(c, cell=8 * 480, rest=1, carrier=240)
GAP = [0] * 3  # 24 periods; a 0 is 24 periods of field, a 1 is 56


def write(block, data):
    return GAP + [v for b in f"100{data:032b}{block:03b}" for v in [1] * (7 if b == "1" else 3) + GAP] + [1] * 80


BENCH = "player"
FILES = {"bytes": waves.pack([1] * 56 + write(0, 0x00148040) + write(3, 0xDEADBEEF), 1)}
RATE = 2_000_000
DECODE, MORE = "t55xx:data=0", ["-A", "t55xx=start_gap:write_mode_exit:opcode:lock:data:password:address:bitrate"]
WANT = ["Start gap", "Write mode exit", "Opcode: 10", "Lock: 0", "Data: 148040", "Addr: 0", "Safer Key: 0", "Data Bit Rate: RF/64", "Modulation: Manchester", "Max-Block: 2", "PWD: 0",
        "Start gap", "Write mode exit", "Opcode: 10", "Lock: 0", "Data: DEADBEEF", "Addr: 3"]
