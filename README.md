![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# Chipmunk: a protocol emulator fabric for the Jane Street ASIC contest

SystemVerilog on the [Tiny Tapeout](https://tinytapeout.com) template (IHP CMOS5L, `ttihp27a` shuttle, 8x4 tiles, 60 MHz).
Rules: https://blog.janestreet.com/protocol-emulator-asic-competition/

Protocols are wired, not programmed. The chip holds small generic units (counters,
shift registers, logic tables, state tables, pins, FIFOs) and a crossbar between
them. The host loads settings and connections over SPI, and the units become a
UART, an SPI controller, an I2C controller, or several at once. No instructions run.

60 protocols, one per specification: the 42 of the freeze experiment and 18 later ones, all in simulation
(`python3 host/frozen.py` lists them). Separately, sigrok's own decoders read the chip's wires for 100 of the 102
protocols and devices that sigrok knows (`trial/`).

| path | what |
| --- | --- |
| `src/cnt.sv` `shr.sv` `pin.sv` `glue.sv` `fifo.sv` `fsm_ram.sv` `crc.sv` | the units |
| `src/block.sv` | a block of units, the wires between them and its registers; the chip has three |
| `src/fabric.sv` | the three blocks, the wires and FIFO links between them, the CRC, the register map |
| `src/host_port.sv` | host SPI port and its commands |
| `src/tt_um_mrroy09_chipmunk.sv` | Tiny Tapeout top level |
| `host/chipmunk.py` | named connections and formulas to register writes |
| `host/place.py` | puts several protocols on the chip at once, wherever there is room |
| `test/fabric_config.py` | example: SPI, I2C and UART on one chip at once |
| `test/ws2812_config.py` | example: a WS2812 LED strip, a protocol the units were not designed for |
| `test/spi_target_config.py` | example: SPI target, up to 4 MHz |
| `test/i2s_config.py` | example: I2S audio out, 16-bit stereo |
| `test/onewire_config.py` | example: 1-Wire controller for a DS18B20 thermometer |
| `test/bridge_config.py` | example: UART to SPI adapter, both ways, with no host after setup |
| `test/i2c_spi_config.py` | converter: an SPI chip on an I2C bus; each I2C write is one SPI transfer |
| `test/spi_i2c_config.py` | converter: an I2C bus for an SPI controller; each SPI transfer is one I2C transfer |
| `test/i2c_uart_config.py` | converter: a UART on an I2C bus, both ways |
| `test/can_uart_config.py` | converter: a CAN bus on a computer's serial port |
| `test/can_config.py` | example: CAN data frames out, with bit stuffing and CRC |
| `test/can_listen_config.py` | example: CAN listener; fits on the chip next to the sender |
| `test/can_ack_config.py` | example: CAN receiver that finds the end of a frame, checks the CRC and acknowledges; an FSM of 40 states |
| `test/can_arb_config.py` | example: CAN sender that waits for a free bus and gives way to another sender |
| `test/dmx_config.py` | example: DMX512 stage lighting out |
| `test/ps2_config.py` | example: PS/2 keyboard in |
| `test/nec_config.py` | example: NEC infrared remote control out |
| `test/dshot_config.py` | example: DShot600 to a drone's motor controller |
| `test/wiegand_config.py` | example: Wiegand card reader in |
| `test/dht22_config.py` | example: DHT22 or DHT11 temperature and humidity sensor |
| `test/rs485_config.py` | example: RS-485 sender that switches its driver, for Modbus RTU |
| `test/dali_config.py` | example: DALI lighting control out |
| `test/jtag_config.py` | example: JTAG controller, to program and debug chips |
| `test/lin_config.py` | example: LIN commander, sends and hears the answers |
| `test/dcc_config.py` | example: DCC model railway control out |
| `test/hx711_config.py` | example: HX711 amplifier for scales |
| `test/nec_listen_config.py` | example: NEC infrared remote control in |
| `test/i2c_target_config.py` | example: I2C target, the chip as a sensor or memory |
| `test/swd_config.py` | example: SWD, to debug ARM chips |
| `test/mdio_config.py` | example: MDIO, to set up Ethernet chips |
| `test/ethernet_config.py` | example: 10BASE-T Ethernet out, with link pulses |
| `test/ethernet_rx_config.py` | example: 10BASE-T Ethernet in |
| `test/usb_config.py` | example: a low-speed USB device; the host program answers the requests |
| `test/ssi_config.py` | example: SSI absolute encoder |
| `test/quadrature_config.py` | example: quadrature encoder, counts steps both ways |
| `test/servo_config.py` | example: hobby servo |
| `test/biss_config.py` | example: BiSS-C absolute encoder |
| `test/stepper_config.py` | example: stepper motor driver, an exact number of steps |
| `test/wave_config.py` | example: plays and records any slow wave on one wire |
| `test/pair_config.py` | example: plays any slow wave on two wires |
| `test/match_config.py` | example: a UART listener that keeps only the bytes it is asked for |
| `host/waves.py` | the waves of 15 protocols, worked out by the host for the players and the recorder |
| `trial/` | all 102 of sigrok's protocol decoders, the first 20 drawn at random, each judged by sigrok on the chip's wires: rules, draw, settings, testbenches, results |
| `host/frozen.py` | counts the protocols, and from git those added after the chip design was frozen |
| `test/protocols.py` | every protocol by itself, for `place.py`; run it to count which sets fit |
| `host/usage.py` | counts the units each protocol uses (the table below) |
| `test/*_tb.sv`, `test/codes.py` | unit tests (iverilog); `test/test.py` tests the chip through its pins (cocotb) |
| `formal/` | proofs of each kind of unit on the chip, for any length of time (what is promised is at the top of each file), and of the wiring between them as `host/chipmunk.py` sets it (`wiring.py`), and of the host port, from the SPI wires to the register writes and back (`host_port_formal.sv`), and that protocols sharing the chip cannot disturb each other (`isolation.py`); `broken.py` checks that they notice bugs |
| `src/uart_tx.sv` | a fixed UART transmitter with a bounded proof; the reference for `uart_units_tb`, not on the chip |

```bash
make lint          # verilator -Wall
make -j12 unit     # unit tests, side by side
make sim           # chip-level tests (creates test/.venv with uv on first run)
make test          # all of the above
make formal        # proofs of the seven units, the wiring, the host port, uart_tx and isolation (docker: hdlc/formal:all)
make area          # logic loop check, cells and area (docker: hdlc/yosys)
```

Current size after place and route: 665,600 um^2 of cells and 76,200 um^2 for the five memory blocks that hold the FSM tables; the layout fills 61% of the 8x4 tiles.

What each protocol uses, out of the number on the chip (`python3 host/usage.py`):

| Protocol | Pins (20) | CNT (18) | GLUE (36) | SHR (6) | FSM (5) | FSM states (320 rows) | CRC (1) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UART send | 1 | 1 | - | 1 | - | - | - |
| UART receive | 1 | 2 | 2 | 1 | - | - | - |
| SPI controller | 4 | 2 | 5 | 1 | - | - | - |
| SPI target | 4 | 1 | 4 | 1 | - | - | - |
| I2C controller, write and read | 2 | 3 | 7 | 1 | 1 | 9 | - |
| I2S audio out | 3 | 3 | 5 | 1 | - | - | - |
| WS2812 LED strip | 1 | 2 | 4 | 1 | 1 | 4 | - |
| 1-Wire controller | 1 | 4 | 5 | 1 | 1 | 8 | - |
| DMX512 lighting out | 1 | 2 | 2 | 1 | 1 | 5 | - |
| PS/2 keyboard in | 2 | 3 | 2 | 1 | - | - | - |
| NEC infrared out | 1 | 4 | 6 | 1 | 1 | 8 | - |
| CAN frames out | 1 | 4 | 7 | 1 | 1 | 4 | 1 |
| CAN listener | 1 | 3 | 5 | 1 | 1 | 4 | - |
| CAN receiver that acknowledges | 2 | 4 | 9 | 1 | 1 | 40 | 1 |
| CAN sender that waits and gives way | 2 | 6 | 12 | 1 | 1 | 7 | 1 |
| DShot600 to a motor controller | 1 | 2 | 4 | 1 | 1 | 4 | - |
| Wiegand card reader in | 2 | 3 | 5 | 1 | - | - | - |
| DHT22 / DHT11 sensor | 1 | 4 | 3 | 1 | - | - | - |
| RS-485 / Modbus out | 2 | 2 | 3 | 1 | - | - | - |
| DALI lighting out | 1 | 2 | 7 | 1 | 1 | 5 | - |
| JTAG controller | 4 | 2 | 5 | 2 | - | - | - |
| LIN commander, sending | 1 | 2 | 2 | 1 | 1 | 3 | - |
| LIN commander, hearing the bus | 1 | 2 | 2 | 1 | - | - | - |
| DCC model railway out | 1 | 2 | 3 | 1 | 1 | 4 | - |
| HX711 scales | 2 | 3 | 5 | 1 | - | - | - |
| NEC infrared in | 1 | 4 | 3 | 1 | - | - | - |
| SWD debug port | 2 | 2 | 8 | 2 | - | - | - |
| MDIO to an Ethernet chip | 2 | 2 | 8 | 2 | - | - | - |
| SSI encoder | 2 | 2 | 5 | 1 | - | - | - |
| Quadrature encoder | 2 | - | 7 | 1 | - | - | - |
| Hobby servo | 1 | 3 | 3 | - | - | - | - |
| 10BASE-T Ethernet out | 2 | 6 | 12 | 1 | - | - | - |
| 10BASE-T Ethernet in | 1 | 3 | 4 | 1 | - | - | - |
| Low-speed USB device (two blocks) | 2 | 6 | 14 | 3 | 1 | 59 | - |
| I2C target | 2 | 1 | 12 | 1 | 1 | 16 | - |
| Wave player, for the codes of host/waves.py | 1 | 2 | 3 | 1 | - | - | - |
| Wave recorder, for the codes of host/waves.py | 1 | 3 | 5 | 1 | - | - | - |
| BiSS-C encoder | 2 | 2 | 5 | 1 | - | - | - |
| Stepper motor driver (and a pin for the direction) | 1 | 2 | 3 | - | - | - | - |
| Two-wire wave player: TM1637, ARINC 429, MIL-STD-1553 out | 2 | 2 | 3 | 2 | - | - | - |
| UART to SPI bridge, both ways | 6 | 6 | 10 | 3 | - | - | - |

Pins are 8 both ways, 7 out only and 5 in only. The units sit in three blocks, each with 6 CNTs,
12 GLUEs and 2 SHRs; only the FSMs (2, 2, 1) and the pins (8, 7, 5) differ. A protocol has to fit
in one block. Three CROSS wires from each block, and a link from any RX FIFO to any TX FIFO,
connect protocols in different blocks. That makes converters that need no host once they are set
up: five so far, between UART, SPI, I2C and CAN. The links carry the bytes; where a transfer on
one side has to be a transfer on the other, CROSS wires carry its beginning and end.

Of the 703 pairs of the 38 single protocols, all fit at once but three: CAN frames out,
the CAN receiver that acknowledges and the CAN sender that gives way each need the one CRC unit.
Of 150 random sets each, all the sets of three fit, 88% of the sets of four and 63% of the
sets of five. JTAG, SWD, MDIO, LIN and the two-wire player need two of the 6 SHRs each; Ethernet out,
the I2C target and the CAN sender that gives way fill all 12 GLUEs of a block. The USB device is
not among the 38: it takes a whole block and part of a second, and the placer handles one block
(`python3 test/protocols.py`).

All of these run in simulation; none has been tried on a real device yet. For SIRC, EV1527, S.BUS, J1850, IRIG-B, TM1637,
ARINC 429 and MIL-STD-1553 that is `test/codes.py`: receivers written from the standards, apart from `host/waves.py`, measure every pulse on the wire.

### Protocols cannot disturb each other

Proven for the whole fabric, any settings and any length of time (`formal/isolation.py`): take any set of units that listen
only to each other. Whatever the rest of the chip is set to, hears or is sent, also while it is being set up, those units do
the same on every clock: every register, pad and byte. So a protocol does next to others what it does
alone. `host/place.py` checks for every set it places that the units of each protocol have no ties to others.

What it asks of the host: units in one block start and stop together, so an FSM table can only be loaded while everything in
its block stands still; the two bytes of a table row are written one after the other; and no link left from
an earlier protocol takes bytes from a lane in use (the library sets every register it does not use to 0). Not covered: whether the host's one SPI port is fast enough for all of them, and anything electrical.

### After the freeze

42 protocols: 10 before the chip design was frozen at `88aff10` and 32 after it (17 with settings of their own, 15 worked out by the host).
`python3 host/frozen.py` works this out from git and lists every protocol with the commit that
added it, then the 18 that came later: the USB device, AC'97, EM4305, S/PDIF, GPIB, Commodore's IEC, the MCS-48 bus, LPC, SWIM,
AUD, SDA 2506, DSI, FlexRay frames, DCF77, an ISO 14443 A reader, USB Power Delivery, T5577 and the Maple bus. All but
the USB device live in `trial/`; eleven only send, and of FlexRay, USB Power Delivery and the Maple bus that is a small part. The freeze is `88aff10`. Four things changed on the chip after it, for no protocol in
particular: a comparator on each SHR, the FSM tables moved into memory blocks (both below),
the units now sit in three equal blocks instead of two halves and a smaller third one, and an SHR
shows its byte in the clock of its last shift. None of the 42 needs any of these. The blocks gave
many units and pins another number, so most settings files changed with them, but no protocol
needed another unit or another formula. Before the last change a receiver spent a GLUE on storing
its byte a clock after the last shift; 13 settings files lost that GLUE, and every protocol in
them ran with it before. One settings file changed to mend a
fault: the CAN listener lost a frame when its bit timer ticked in the very clock a start bit arrived. The waves come from the host: the chip plays and records them with
exact timing but knows nothing of the protocol.

Each SHR compares its 8 bits with a value under a mask, both set by the host, and offers the
result to the FSMs and GLUEs of its block as `match`. An FSM row can wait for a byte and
branch on it, which lets the chip answer to an address or drop bytes meant for others without
the host. `test/match_config.py` is the example.

Each FSM keeps its table in a 64x16 memory block of the kit instead of in registers: 64 rows
for each of the five FSMs, 320 in all, where there were 56. A row waits for one input, then
goes to a row of its choice if a second input is 1, else to the row below it. The host loads a
table like any other registers, while the FSM's block stands still; reset does not clear the tables.
The longest table so far, the USB device, has 59 states and takes 63 rows;
the FSMs before the blocks held 16 states.

Not done yet: I2C clock stretching. An I2C controller that starts again without a stop is in
`trial/i2c_host.py`.

### USB and Ethernet

Both came after the chip was final, as settings only. Neither is among the 42 above: the USB
device needs the comparator and the long FSM table, and Ethernet in is the other side of a
protocol already counted.

**Low-speed USB device** (`test/usb_config.py`, 1.5 Mbit/s, a bit is 40 clocks). The chip finds
the bits from the edges of D-, takes out and puts in the stuffed bits, and stores every packet. It
sends ACK after a SETUP or OUT with data to its address, and after an IN the packet the host
program left in the TX FIFO, or NAK if there is none. These answers are due within 6.5 bit
times (4.3 us), too soon for a program behind an SPI port; the chip's begin 2.2 to 5.2 bit times
after the host's packet. Everything slower is the host program's: descriptors, the 16-bit
checksums, the address. In `test/test.py` a model of a USB port sets up a keyboard as Linux
would and reads two key presses from it. Limits: the chip says ACK before the checksum of a
packet is checked (the CRC unit cannot check a checksum that is sent upside down, as USB's are),
so the host program can only drop a damaged packet, not have it sent again; every endpoint
shares one TX FIFO; a bus reset is not reported. It takes every unit of one block, and 2 GLUEs
and an SHR of a second.

**10BASE-T Ethernet in** (`test/ethernet_rx_config.py`). A bit is 6 clocks. Each edge in the
middle of a bit starts a wait of 4 clocks, then the SHR takes the line: the first half of the
next bit. The comparator finds the start of the frame, and the frame ends when the line has been
still for 2 bits. Frames of 64 to 1518 bytes arrive whole with the sender's clock 1% off. Limit:
an edge may be 8 ns off its place, where the standard asks for 13.5 ns; 6 samples a bit allow no
more. The host must read at 10 Mbit/s to keep up with a long frame.

Neither has been tried on a real cable.

### A random sample of sigrok's protocols

How many protocols that someone else listed can the chip speak, with no change to it? The list
is the 102 protocol decoders of `sigrok-cli` 0.7.2. The rules (`trial/RULES.md`) were written
first; then a public random number (drand round 6756976) picked 20. For each, the chip's wires
were recorded in simulation at real time and given to sigrok's own decoder, which had to show
what was sent with no complaint.

**20 of 20 passed** (`trial/RESULTS.md`), in 66 minutes of work. 7 were in the repository
already, 2 were the USB device above, 5 needed only host code on settings that were there
(a radio chip on SPI, Modbus, a trace port on a UART, two RFID waves), and 6 needed new settings:
AC'97, two I2C devices that need a repeated start, a PS/2 keyboard, S/PDIF out and GPIB.
If fewer than 90 of the 102 would pass, a sample of 20 with no failure has under a 5% chance.

Then all the others were done too, under the same rules: **100 of 102 pass**. The two that fail are `mlx90614`, whose decoder
expects a write where the data sheet has a read, and `z80`, whose bus has more wires than the chip has pins. These are decoders and not
protocols: 20 of those 82 are devices on SPI and 12 on I2C. Two very slow ones were run faster than real.

What that number does not say: it is simulation of the RTL; the testbenches fill the fabric
directly with the bytes the host port would bring; a pass is one side of the protocol and a few
messages, not conformance; the same AI model that wrote the other settings did the work; and
the rules were not published before the draw. Some passes have plain limits: S/PDIF's edges are
up to 0.16 cell from each other (a 60 MHz clock cannot make a cell of 9.77 clocks), and GPIB
only sends.

GPIB shows a use of the comparator that was not planned: an SHR shows the bit it would shift
out and, through its comparator, any other of its bits. Five SHRs that never shift hold the
8 data wires, EOI and ATN, and one FSM does the handshake.

### Not supported

Protocols that other chips of this kind offer, or that people ask for, and why this one does not:

| Protocol | Why not |
| --- | --- |
| USB host | not worked out: the device side takes more than a block |
| 100 Mbit/s Ethernet, USB high speed, HDMI, RMII | faster than a 60 MHz chip can go |
| QSPI, SD cards in 4-bit mode | not tried. An SHR handles one wire and there are 6, so little is left for anything else |
| LPC at 33 MHz | it runs at 15 MHz (`trial/lpc.py`) |
| Listening to a parallel bus of 8 wires | 8 wires do not go into 6 SHRs; sending works (`trial/parallel.py`, GPIB above) |
| CAN FD | its checksums have 17 and 21 bits, the CRC has 16; the rate also changes inside a frame |
| CAN, as a full node | the parts work one at a time: a receiver that acknowledges, and a sender that waits for a free bus and gives way. Both need the one CRC unit, so not at once. No error frames; a frame that gave way is sent again by the host; only 11-bit identifiers are acknowledged |
| ARINC 429 and MIL-STD-1553 in | sending works; receiving two wires at once has not been worked out |
| S/PDIF in | sending works (above); receiving needs the sender's clock found from the edges, not tried |
| I3C | the change from open drain to push-pull inside a frame has not been tried |
| Radio, RFID and wireless charging, by itself | the chip makes or reads the digital wave; the analog front end has to be outside, and none has been tried |

Push to GitHub for the full flow: GDS, precheck, gate level test, viewer.
