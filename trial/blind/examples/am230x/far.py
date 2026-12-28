"""Example test: the chip asks an AM2302 for a reading; the far end is the sensor. See sheet.md."""
WIRES = {"sda": 1}
ANSWER = [0x02, 0x8C, 0x01, 0x5F, 0xEE]  # the datasheet's example: 65.2 %, 35.1 C
TIME = 0.1
QUIET = 0.001
RATE = 1_000_000
DECODE = "am230x:sda={sda}"
WANT = ["Start", "Response", "Byte: 0x02", "Byte: 0x8c", "Humidity: 65.2 %", "Byte: 0x01", "Byte: 0x5f", "Temperature: 35.1 °C",
        "Byte: 0xee", "Checksum: OK", "End"]


async def far(w, answer):
    async def low(seconds):
        w.set("sda", 0)
        await w.wait(seconds)
        w.set("sda", None)

    while True:
        await w.fall("sda")
        began = w.now()
        await w.rise("sda")
        if w.now() - began < 0.001:
            continue  # too short to be a request
        await w.wait(30e-6)
        await low(80e-6)
        await w.wait(80e-6)
        for byte in answer:
            for i in range(7, -1, -1):
                await low(50e-6)
                await w.wait(70e-6 if byte >> i & 1 else 26e-6)
        await low(50e-6)


async def ideal(w, message):
    """The one that asks, in place of the chip."""
    await w.wait(0.001)
    w.set("sda", 0)
    await w.wait(0.002)
    w.set("sda", None)
    await w.wait(0.006)
