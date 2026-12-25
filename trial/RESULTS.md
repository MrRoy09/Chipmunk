# A random sample of sigrok's protocols: results

Rules: `RULES.md`, written before the draw. Sample: `SAMPLE.txt` (drand round 6756976).
Run on 2026-12-24, 19:28 to 20:34 UTC, on `src/` of commit `7984f75`, with no change under `src/`.

**20 of 20 pass.** Each was judged by sigrok's own decoder (`sigrok-cli` 0.7.2) on the wires
recorded from simulation, at real time (no timing was scaled). `python3 trial/judge.py <name>`
repeats any of them; after the last one all 20 were run again from scratch with the final tools.

Read the limits below before quoting the number.

## The twenty

"In the repository" means the settings were there before the draw and were used as they were.
"Host frames" means the chip's settings were already there, and the new part is host code that
makes the bytes or the wave. "New" means settings written during the trial.

| # | Decoder | The chip is | Settings | Minutes | What sigrok read |
|---|---|---|---|---|---|
| 1 | `ac97` | AC'97 controller | new (4 CNT, 12 GLUE, 3 SHR) | 7 | a register write, a read with the codec's answer, two samples |
| 2 | `em4305` | RFID reader's field | host frames (wave player with carrier) | 2 | a write of a word and a login, parities right |
| 3 | `arm_tpiu` | trace port on a UART | host frames (RS-485 sender) | 1 | 28 bytes of one source and the changes of source |
| 4 | `em4100` | RFID tag | in the repository (wave) | 3 | the tag's number, all parities right |
| 5 | `ook` | 433 MHz sensor, the data wire | host frames (wave player) | 4 | all 60 bits of a Manchester packet |
| 6 | `usb_signalling` | low-speed USB device | written the day before the draw | 4 | 12 packets, 5 of them the chip's, with stuffed bits |
| 7 | `am230x` | reader of the sensor | in the repository (DHT22) | 2 | two readings; these bits are the testbench sensor's, the chip read the same |
| 8 | `modbus` | Modbus client on RS-485 | host frames (RS-485 sender, UART receiver) | 1 | two requests and the server's two answers, checksums right |
| 9 | `mxc6225xu` | I2C controller | new (I2C with repeated start: 3 CNT, 8 GLUE, 1 SHR, 1 FSM of 11 states) | 2 | a register set up, three registers read |
| 10 | `usb_packet` | low-speed USB device | as 6, same run | 0 | the chip's ACK, NAK and a data packet with a good checksum |
| 11 | `ds1307` | I2C controller | as 9 | 12 | a time written and the same time read back |
| 12 | `jtag` | JTAG controller | in the repository | 1 | an instruction written, an IDCODE read |
| 13 | `ps2` | PS/2 keyboard | new (3 CNT, 4 GLUE, 1 SHR) | 3 | 5 key codes, parity right |
| 14 | `spdif` | S/PDIF sender, 48 kHz | new (6 CNT, 7 GLUE, 1 SHR, 1 FSM of 28 states) | 7 | 195 frames: every preamble and sample, the block start |
| 15 | `spi` | SPI controller | in the repository (6 MHz in place of 10) | 0 | 8 transfers, both directions |
| 16 | `cc1101` | SPI controller of a radio chip | host frames (SPI controller) | 2 | strobes, single and burst writes and reads, status |
| 17 | `mdio` | MDIO controller | in the repository | 1 | a write and two reads, every field |
| 18 | `swd` | SWD debugger | in the repository | 2 | line resets, the switch from JTAG, five transfers |
| 19 | `gpib` | GPIB controller and talker | new, all three blocks (1 CNT, 9 GLUE, 5 SHR, 1 FSM of 8 states, 13 pins out, 2 in) | 11 | 9 of 10 bytes: commands, `*RST`, a line feed with EOI |
| 20 | `cec` | HDMI-CEC sender | in the repository (wave) | 4 | two messages, opcodes and acknowledges |

By kind: 7 were in the repository, 2 (USB) were written the day before the draw as the stretch
goal, 5 needed only host code on settings that were there, and 6 needed new settings. The new
settings took 7 (AC'97), 2 (I2C), 3 (PS/2), 7 (S/PDIF) and 11 (GPIB) minutes. Of the 66 minutes, about 18 went to a testbench
that waited for ever, a sigrok option that never returns, and one long simulation.

## What a pass does not mean

- **Simulation of the RTL only.** Not the gate-level netlist, not hardware.
- **Not through the SPI host port.** The rule says "set up only through its host port". The
  testbenches write the same list of (address, byte) that the host port takes, and push bytes
  as the host port does, but into the fabric directly (`test/bench.svh`). The host port is
  tested elsewhere (`make sim`). This matters for number 14, which needs 336,000 bytes a second
  with no gap over 24 us, and for number 19, where the host queues five bytes for each GPIB byte.
- **One side, a few messages.** Not conformance. Where the chip only talks or only listens, the
  other half is the testbench's: in 7 the bits sigrok reads are the sensor model's, in 20 the
  acknowledge is the TV model's.
- **Who did it.** Claude, which also wrote the repository's settings. The result measures the
  hardware, not how easy the chip is to program.
- **Not provable from outside.** The rules were not published before the draw; the repository
  is private.

## Limits found, by protocol

- **14 S/PDIF.** A cell is 9.77 clocks, so the chip mixes cells of 9 and 10 clocks. The rate is
  exact; the edges lie within 0.16 cell of each other. A 60 MHz clock cannot do better than 0.1.
  From memory, and not checked against the standard's text, a sender may have 0.05 and a
  receiver must take 0.2.
- **19 GPIB.** It sends only. To listen it would need 8 wires into 6 shift registers. DIO2 and
  DIO6 are on pins that only drive, so no other device may talk. An OUT pin is low until the
  settings are in, so ATN, IFC and REN are low until then (acceptable for a controller that
  starts by clearing the bus); DAV and EOI are on PINs, which rest high. No check for a bus
  with no listener.
- **13 PS/2.** The keyboard does not hear commands from the computer.
- **1 AC'97.** The codec gives the bit clock; the chip keeps only the frame after one it sent.
- **9, 11 I2C.** After a refused byte the host must clear the FIFO before it says stop.
- **6, 10 USB.** As in the README: ACK before the checksum is checked, one FIFO for all endpoints.

## Where the test was shaped to the decoder

Each of these changes what was sent or recorded, never what the decoder is:

- `ook`: the decoder loses the last bits of any packet, so 4 more bits follow the packet.
- `ps2`: the decoder shows a byte at the next falling clock edge and loses that edge, so the
  testbench's computer holds the clock low after each byte, as a PC does.
- `spdif`: the decoder takes the time from the start of the record to the second edge as a
  pulse, so the record starts one sample before the chip's first edge (`CUT`).
- `gpib`: the decoder shows a byte when the next one begins, so never the last; a second UNL
  ends the run. Its option for the last byte (`sample_total`) never returns in this version.
- `em4100`: read with `polarity=active-high`.
- `cc1101`: after a single read the decoder words the status as "bytes free in TX FIFO"; the
  number is right.

## What the number says about the other 82

If K of the 102 would pass under these rules, the chance that 20 drawn at random all pass is
C(K,20)/C(102,20). That is under 5% for K below 90. So: at least 90 of the 102 (88%), with 95%
confidence, under the same rules and the same worker.

Not drawn, and my guess only: `mcs48` needs 22 wires and the chip has 20 pins; `lpc` runs four
wires in step at 33 MHz; `z80` with its address bus does not fit. A clocked parallel bus is
still out; GPIB works because its handshake waits.

## What the trial added

- `trial/i2c_host.py`: an I2C controller that starts again without a stop (the README had this
  as not done). 2 more FSM states and 1 more GLUE than `fabric_config.i2c`.
- `trial/ac97.py`, `trial/ps2.py`, `trial/spdif.py`, `trial/gpib.py`: new settings.
- A way to show two bits of a shift register at once: the bit it would shift out, and any
  other through its comparator. GPIB uses it to hold 10 wires in 5 shift registers.
- `trial/judge.py`: runs a testbench and gives the recorded wires to sigrok.
