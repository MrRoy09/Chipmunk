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
  was private then.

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

# The extension: the other 82

Rules: the last section of `RULES.md`, written before any work on number 21. Order: `ORDER.txt`, the
same drand round. Run from 2026-12-25 20:31 to 22:08 UTC, on `src/` of commit `7984f75`, with no change
under `src/`. Nothing was skipped.

**80 of 82 pass, 2 fail. With the first 20 that is 100 of 102.** This is a count of the whole list, not an
estimate. The random sample stays 20 of 20. After the last one all were judged again from scratch with
the final tools.

The two that fail:

- **35 `mlx90614`: the decoder disagrees.** The chip's read is the data sheet's: write the command, start
  again, read three bytes, checksum right. The decoder waits for a write after the repeated start,
  which no such read has, and shows nothing.
- **79 `z80`: too few pins.** The bus has 29 wires, the chip drives 15. Not built. The decoder needs only 11 of the
  29, so a bus without its address could perhaps be decoded; that would not be a Z80 bus.

| Kind | Count | Decoders (number in the order) | Settings |
|---|---|---|---|
| SPI | 20 | microwire 23, rgb_led_spi 25, max7219 28, nrf24l01 30, spiflash 32, mrf24j40 34, st7735 48, nes_gamepad 52, ssi32 54, sdcard_sd 56, x2444m 60, adf435x 62, avr_isp 64, sdcard_spi 69, rfm12 71, eeprom93xx 81, ade77xx 82, enc28j60 85, tlc5620 98, adns5020 102 | new: one controller for all four modes, `spi_host.py` |
| I2C | 12 | i2c 22, lm75 31, mlx90614 35 (fail), hdcp 37, xfp 40, eeprom24xx 43, nunchuk 53, rtc8564 58, tca6408a 80, edid 94, pca9571 97, atsha204a 100 | the first trial's `i2c_host.py` |
| Own settings, as they were | 13 | can 41, usb_request 42, jtag_stm32 45, lin 46, ieee488 57, rgb_led_ws281x 61, dali 63, stepper_motor 66, jtag_ejtag 75, dmx512 78, i2s 84, cfp 86, ir_nec 33 | in the repository (ieee488: the first trial's GPIB) |
| One wire, worked out by the host | 12 | dsi 24, morse 29, flexray 38, dcf77 55, miller 59, ir_rc5 65, usb_power_delivery 67, ir_rc6 74, t55xx 88, qi 92, ook_oregon 93, rc_encode 95 | in the repository: the wave player |
| Two wires, the same way | 2 | maple_bus 87, wiegand 96 | in the repository: the pair player |
| UART | 6 | arm_etmv3 26, pan1321 36, midi 39, amulet_ascii 77, uart 89, arm_itm 101 | in the repository: RS-485 sender and UART receiver |
| 1-Wire | 5 | onewire_network 27, ds2408 44, ds28ea00 50, ds243x 90, onewire_link 91 | in the repository |
| Many wires in step | 8 | parallel 47, aud 49, swim 70, tdm_audio 72, graycode 73, sda2506 76, lpc 83, seven_segment 99 | new: `lanes.py`, `lpc.py` |
| One of a kind | 3 | iec 21, pwm 51, mcs48 68 | new |
| Not built | 1 | z80 79 (fail) | |

Decoders of one bus were worked on together, so there are no minutes for each.

## What to know before quoting it

- **The limits of the first 20 hold here too:** simulation of the RTL, not through the SPI host port, a few
  messages, not conformance, and all of it Claude's work.
- **Many decoders, fewer protocols.** 20 are devices on SPI and 11 are devices on I2C: one controller each, with other bytes.
  The number says what the chip can talk to, not that it has 100 protocols.
- **Only sending.** In aud, tdm_audio, graycode, seven_segment, parallel, pwm, stepper_motor, maple_bus, wiegand,
  flexray, usb_power_delivery and the other codes of the wave player nobody answers and the testbench checks little or nothing: sigrok is
  the only check. For flexray, usb_power_delivery and maple_bus that is a small part of the protocol.
- **Two were scaled**, as the rules allow for messages over 20 ms: morse by 1000, dcf77 by 10,000.
- **Slower than the bus can go:** lpc runs at 15 MHz (33 is the most).

## Where the test was shaped to the decoder

What was sent or recorded, never the decoder:

- lpc: the decoder counts a nibble twice if a wire changes while the clock is high. So the chip changes LAD while it is low, and
  the target answers just after the clock falls; a real one answers within 11 ns of the rise.
- dsi: speed and polarity are as the decoder has them. I did not confirm them against a primary source.
- dmx512: a gap after every byte (allowed), as the decoder misses the start of a byte that follows without one; a
  whole packet of 512 channels; the record starts at the first edge.
- jtag_ejtag: the control register is read again after each step, as debuggers do; the decoder shows
  a register one scan late.
- swim: the decoder crashes on raw samples, so the same samples go in as a `.sr` file (`SR` in `judge.py`).
- ir_rc5, ir_rc6: sigrok gets the output of a model of a receiver module, as its decoders take no carrier.
- lm75, nunchuk, sdcard_spi, rfm12, amulet_ascii: messages that this version of the decoder cannot read, or
  crashes on, were left out. adf435x: register 0 is written twice. st7735: a NOP ends the run. adns5020: 125 kHz.
- ook_oregon: extra bits at the end. can: only frames of 4 bytes.
- `ALLOW` lists lines that look like complaints and are not: names of status bits (sdcard_sd, sdcard_spi), the name of a
  message (qi), an error reply sent on purpose (pan1321), "no copper cable" (xfp), the seconds before the first whole minute (dcf77).

## Found on the way

- `test/wave_config.py` with a carrier: from the end of the setup until the shift register's first 1s are gone (up to 8 cells) the
  carrier is on. An infrared LED lights for 0.9 ms (RC-5) or 3.6 ms (RC-6) before the first message. The version without a carrier waits. Not
  changed; `ir_rc5.py` and `ir_rc6.py` do the wait themselves.
- A shift register that sends and hears at once loses one bit in eight if the next byte is loaded in the clock of the last
  shift (the load wins). `lanes.py` works around it; `jtag_config.py` loads a clock later and does not have it.
- The guess above was wrong about two of three: `mcs48` needs 14 wires, not 22, and `lpc` works at 15 MHz.
