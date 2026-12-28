"""Example test: the chip is an SPI controller (mode 0), the far end a device that answers. See sheet.md."""
WIRES = {"sck": 0, "mosi": 1, "cs": 1, "miso": 1}  # each wire, and its level while nothing drives it
MESSAGE = [0x9F, 0x00, 0x00, 0x00]                 # what the chip is to send: here the bytes of one transfer
ANSWER = [0xFF, 0xEF, 0x40, 0x18]                  # what the far end is to send
TIME = 0.001     # seconds of real time after the settings are in; the run ends then at the latest
QUIET = 0.0001   # and earlier, once the host has returned and no wire has moved for this long
RATE = 60_000_000  # samples a second for sigrok
DECODE = "spi:clk={sck}:mosi={mosi}:cs={cs}:miso={miso}"
MORE = ["-A", "spi=mosi-transfer:miso-transfer"]
WANT = ["FF EF 40 18", "9F 00 00 00"]
OWN_CLOCK = True  # the chip sends the clock: with its own clock 15% off, the wires are still right


async def far(w, answer):
    """The device: a bit of the answer at the start, the next one each time the clock falls."""
    while True:
        await w.fall("cs")
        bits = [b >> i & 1 for b in answer for i in range(7, -1, -1)]
        w.set("miso", bits.pop(0))
        while await w.change("sck", "cs") == "sck":
            if w.get("sck") == 0 and bits:
                w.set("miso", bits.pop(0))
        w.set("miso", None)


async def ideal(w, message):
    """A controller as the standard has it, in place of the chip: for the test's author to try the test."""
    w.set("sck", 0), w.set("mosi", 1), w.set("cs", 1)
    await w.wait(2e-6)
    w.set("cs", 0)
    for byte in message:
        for i in range(7, -1, -1):
            w.set("mosi", byte >> i & 1)
            await w.wait(100e-9)
            w.set("sck", 1)
            await w.wait(100e-9)
            w.set("sck", 0)
    await w.wait(100e-9)
    w.set("cs", 1)
