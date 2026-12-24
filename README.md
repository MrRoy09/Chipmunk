![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# Chipmunk: a protocol emulator fabric for the Jane Street ASIC contest

SystemVerilog on the [Tiny Tapeout](https://tinytapeout.com) template (IHP CMOS5L, `ttihp27a` shuttle, 8x4 tiles, 60 MHz).
Rules: https://blog.janestreet.com/protocol-emulator-asic-competition/

Protocols are wired, not programmed. The chip holds small generic units (counters,
shift registers, logic tables, state tables, pins, FIFOs) and a crossbar between
them. The host loads settings and connections over SPI, and the units become a
UART, an SPI controller, an I2C controller, or several at once. No instructions run.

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
| `test/ssi_config.py` | example: SSI absolute encoder |
| `test/quadrature_config.py` | example: quadrature encoder, counts steps both ways |
| `test/servo_config.py` | example: hobby servo |
| `test/biss_config.py` | example: BiSS-C absolute encoder |
| `test/stepper_config.py` | example: stepper motor driver, an exact number of steps |
| `test/wave_config.py` | example: plays and records any slow wave on one wire |
| `test/pair_config.py` | example: plays any slow wave on two wires |
| `test/match_config.py` | example: a UART listener that keeps only the bytes it is asked for |
| `host/waves.py` | the waves of 15 protocols, worked out by the host for the players and the recorder |
| `host/frozen.py` | counts the protocols added after the chip design was frozen, from git |
| `test/protocols.py` | every protocol by itself, for `place.py`; run it to count which sets fit |
| `host/usage.py` | counts the units each protocol uses (the table below) |
| `test/*_tb.sv` | unit tests (iverilog); `test/test.py` tests the chip through its pins (cocotb) |
| `src/uart_tx.sv`, `formal/` | a fixed UART transmitter with a proof; the reference for `uart_units_tb`, not on the chip |

```bash
make lint          # verilator -Wall
make -j12 unit     # unit tests, side by side
make sim           # chip-level tests (creates test/.venv with uv on first run)
make test          # all of the above
make formal        # bounded proof of uart_tx (docker: hdlc/formal:all)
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

Of the 666 pairs of the 37 single protocols, all fit at once but three: CAN frames out,
the CAN receiver that acknowledges and the CAN sender that gives way each need the one CRC unit.
Of 150 random sets each, 99% of the sets of three fit, 92% of the sets of four and 61% of the
sets of five. JTAG, SWD, MDIO, LIN and the two-wire player need two of the 6 SHRs each; Ethernet,
the I2C target and the CAN sender that gives way fill all 12 GLUEs of a block
(`python3 test/protocols.py`).

All of these run in simulation; none has been tried on a real device yet.

### After the freeze

42 protocols: 10 before the chip design was frozen at `88aff10` and 32 after it (17 with settings of their own, 15 worked out by the host).
`python3 host/frozen.py` works this out from git and lists every protocol with the commit that
added it. The freeze is `88aff10`. Four things changed on the chip after it, for no protocol in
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
The longest table so far, the CAN receiver that acknowledges, has 40 states and takes 44 rows;
the FSMs before the blocks held 16 states.

Not done yet: I2C controller repeated start and clock stretching.

### Not supported

Protocols that other chips of this kind offer, or that people ask for, and why this one does not:

| Protocol | Why not |
| --- | --- |
| USB, as a working device or host | an answer is due within about 5 us of a packet; nothing on the chip can check the packet and choose the answer, and the host is too slow |
| 10BASE-T Ethernet in | not worked out: finding the bits takes a clock that follows the edges at 6 clocks per bit |
| 100 Mbit/s Ethernet, USB high speed, HDMI, RMII | faster than a 60 MHz chip can go |
| QSPI, SD cards in 4-bit mode, LPC, parallel buses | an SHR handles one wire, and 4 or 8 of them would have to run in step |
| CAN FD | its checksums have 17 and 21 bits, the CRC has 16; the rate also changes inside a frame |
| CAN, as a full node | the parts work one at a time: a receiver that acknowledges, and a sender that waits for a free bus and gives way. Both need the one CRC unit, so not at once. No error frames; a frame that gave way is sent again by the host; only 11-bit identifiers are acknowledged |
| ARINC 429 and MIL-STD-1553 in | sending works; receiving two wires at once has not been worked out |
| S/PDIF | 48 kHz needs 9.77 clocks per cell, and a CNT only counts whole clocks |
| I3C | the change from open drain to push-pull inside a frame has not been tried |
| Radio, RFID and wireless charging | not tried; they need an analog front end |

Push to GitHub for the full flow: GDS, precheck, gate level test, viewer.
