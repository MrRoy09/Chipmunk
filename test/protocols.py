"""Every protocol by itself, for place.py: name -> Config.

    python3 test/protocols.py     how many sets of up to 5 different protocols fit,
                                  tried on 300 random sets where there are more
"""
import itertools
import multiprocessing
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "host"))
import can_config  # noqa: E402
import can_listen_config  # noqa: E402
import dali_config  # noqa: E402
import dht22_config  # noqa: E402
import dmx_config  # noqa: E402
import dshot_config  # noqa: E402
import fabric_config  # noqa: E402
import i2s_config  # noqa: E402
import nec_config  # noqa: E402
import onewire_config  # noqa: E402
import ps2_config  # noqa: E402
import rs485_config  # noqa: E402
import spi_target_config  # noqa: E402
import wiegand_config  # noqa: E402
import ws2812_config  # noqa: E402
from chipmunk import Config  # noqa: E402
from place import NoRoom, place  # noqa: E402


def alone(add):
    c = Config()
    add(c)
    return c


PROTOCOLS = {
    "uart_send": alone(fabric_config.uart_send), "uart_receive": alone(fabric_config.uart_receive),
    "spi": alone(fabric_config.spi), "spi_target": spi_target_config.c, "i2c": alone(fabric_config.i2c),
    "i2s": i2s_config.c, "ws2812": ws2812_config.c, "onewire": onewire_config.c, "dmx": dmx_config.c,
    "ps2": ps2_config.c, "nec": nec_config.c, "can": can_config.c, "can_listen": can_listen_config.c,
    "dshot": dshot_config.c, "wiegand": wiegand_config.c, "dht22": dht22_config.c, "rs485": rs485_config.c,
    "dali": dali_config.c,
}


def fits(names):
    try:
        place({n: PROTOCOLS[n] for n in names})
        return True
    except NoRoom:
        return False


if __name__ == "__main__":
    with multiprocessing.Pool(8) as pool:
        for size in (1, 2, 3, 4, 5):
            sets = list(itertools.combinations(PROTOCOLS, size))
            if len(sets) > 1000:
                sets = random.Random(0).sample(sets, 300)
            good = sum(pool.imap_unordered(fits, sets, 8))
            print(f"{size} at once: {good} of {len(sets)} sets fit ({100 * good / len(sets):.0f}%)")
