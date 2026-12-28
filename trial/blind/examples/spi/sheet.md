# Example sheet: an SPI device

Not a case of the trial. It shows the form of a sheet: this page is all the settings author gets.

**The chip is** the SPI controller. **The far end is** a device that answers.

| Wire | Driven by | At rest | What it is |
| --- | --- | --- | --- |
| `sck` | the chip | 0 (the board pulls it down) | clock, 1 to 10 MHz |
| `mosi` | the chip | 1 | data to the device, highest bit first, changes while `sck` is low |
| `cs` | the chip | 1 | low for the whole transfer |
| `miso` | the far end | 1 | data from the device, changes as `sck` falls |

**The message** is a list of bytes (8 bits each). The chip sends all of them in one transfer: `cs` low, 8 clocks a byte, `cs` high.
In the trial's run it is `0x9F 0x00 0x00 0x00`; the bench may give another of the same form.

**The far end answers** `0xFF 0xEF 0x40 0x18`, a byte for each of the chip's.

**Time.** The run ends 1 ms after the host program returns, or once the wires have been still for 0.1 ms.
