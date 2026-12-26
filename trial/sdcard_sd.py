"""An SD card in its own mode (not SPI): the chip is the host and wakes a card, 400 kHz. Only the command wire and the
clock; sigrok's decoder reads no data blocks. The controller of trial/spi_host.py with one wire for both ways."""
from spi_script import BENCH, script, send, setup  # noqa: F401

c, FLAGS = setup(half=75, sdio=1)
STATUS = 0x00000900


def crc7(data):
    r = 0
    for byte in data:
        for i in range(7, -1, -1):
            r = (r << 1 ^ (0x89 if (r >> 6 ^ byte >> i) & 1 else 0)) & 0x7F
    return r


def token(first, value):
    body = [first, *value.to_bytes(4, "big")]
    return body + [crc7(body) << 1 | 1]


def command(n, argument, reply=None):
    ask = token(0x40 | n, argument)
    if reply is None:
        return send(*ask, *[255] * 2)
    return send(*ask, *[255] * (2 + len(reply)), back=[*reply, 255])


assert token(0x40, 0) == [0x40, 0, 0, 0, 0, 0x95] and token(0x48, 0x1AA)[-1] == 0x87
CID = [0x3F, *b"\x03SDSD08G\x80\x12\x34\x56\x78\x01\x4A"]
CID.append(crc7(CID[1:]) << 1 | 1)
FILES = script(send(*[255] * 10), command(0, 0), command(8, 0x1AA, token(8, 0x1AA)), command(55, 0, token(55, 0x120)),
               command(41, 0x40300000, [0x3F, 0xC0, 0xFF, 0x80, 0, 0xFF]), command(2, 0, CID), command(3, 0, token(3, 0x12340500)), command(7, 0x12340000, token(7, 0x700)),
               command(16, 512, token(16, STATUS)), command(17, 0x1000, token(17, STATUS)))
RATE = 6_000_000
DECODE, MORE = "sdcard_sd:cmd=1:clk=0", []
WANT = ["CMD0 (GO_IDLE_STATE): Reset all SD cards", "CMD8 (SEND_IF_COND): Send interface condition to card", "Argument: 0x000001aa", "Reply: R7", "Voltage accepted: 2.7-3.6V",
        "CMD55 (APP_CMD): Next command is an application-specific command", "Reply: R1", "ACMD41 (SD_SEND_OP_COND)", "Reply: R3", "CMD2 (ALL_SEND_CID): Ask card for CID number", "R2",
        "CMD3 (SEND_RELATIVE_ADDR): Ask card for new relative card address (RCA)", "Reply: R6", "CMD7 (SELECT/DESELECT_CARD)", "CMD16 (SET_BLOCKLEN)", "Reply: R1", "Argument: 0x00001000", "CMD17 (READ_SINGLE_BLOCK)", "Reply: R1"]
# The decoder names each of the 32 bits of a card status, set or not; these names look like complaints.
ALLOW = {f"sdcard_sd-1: {n}" for n in ("ADDRESS_ERROR", "BLOCK_LEN_ERROR", "ERASE_SEQ_ERROR", "COM_CRC_ERROR", "CC_ERROR", "ERROR", "AKE_SEQ_ERROR", "Unknown")}
