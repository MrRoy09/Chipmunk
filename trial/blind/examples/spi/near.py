"""Example hand-in: the SPI controller of trial/spi_host.py, 6 MHz."""
import spi_host

c = spi_host.controller(half=5)
WIRES = {"sck": "p0", "mosi": "p1", "cs": "p2", "miso": "in1"}


async def host(h, message):
    await h.push(0, message)
    await h.go(0)
    await h.wait(20e-6)
    return await h.read(0, len(message))  # kept with the run's record
