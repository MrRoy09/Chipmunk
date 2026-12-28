# Example sheet: an AM2302 (DHT22) sensor

Not a case of the trial. It shows a shared wire, a slow protocol, and a chip that only asks.

**The chip is** the one that asks. **The far end is** the sensor.

| Wire | Driven by | At rest | What it is |
| --- | --- | --- | --- |
| `sda` | both, low only | 1 (a resistor pulls it up) | the one data wire |

**The message** is empty: the chip sends no data. Once, it pulls `sda` low for 1 to 20 ms and lets go.

**The far end answers** 20 to 40 us after the wire rises: low 80 us, high 80 us, then 40 bits, the highest first, each a low of 50 us
and a high of 26 us (a 0) or 70 us (a 1), and a last low of 50 us. The 40 bits are the bytes `0x02 0x8C 0x01 0x5F 0xEE`:
humidity 65.2 %, temperature 35.1 C, and their sum. The bench may give others of the same form.

**Time.** One exchange takes over 20 ms, so the times may be scaled (`../BENCH.md`). The run ends 100 ms after the settings are in,
or once the host program has returned and the wire has been still for 1 ms.
