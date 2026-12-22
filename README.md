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
| `src/cnt.sv` `shr.sv` `pin.sv` `glue.sv` `fifo.sv` `fsm.sv` `crc.sv` | the units |
| `src/fabric.sv` | all units, the crossbar, the register map |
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
| `test/can_config.py` | example: CAN data frames out, with bit stuffing and CRC |
| `test/can_listen_config.py` | example: CAN listener; fits on the chip next to the sender |
| `test/dmx_config.py` | example: DMX512 stage lighting out |
| `test/ps2_config.py` | example: PS/2 keyboard in |
| `test/nec_config.py` | example: NEC infrared remote control out |
| `test/dshot_config.py` | example: DShot600 to a drone's motor controller |
| `test/wiegand_config.py` | example: Wiegand card reader in |
| `test/dht22_config.py` | example: DHT22 or DHT11 temperature and humidity sensor |
| `test/rs485_config.py` | example: RS-485 sender that switches its driver, for Modbus RTU |
| `test/dali_config.py` | example: DALI lighting control out |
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

Current size (`make area`): about 465,000 um^2 before place and route; the layout fills 61% of the 8x4 tiles.

What each protocol uses, out of the number on the chip (`python3 host/usage.py`):

| Protocol | Pins (18) | CNT (16) | GLUE (32) | SHR (5) | FSM (5) | FSM states (56) | CRC (1) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UART send | 1 | 1 | - | 1 | - | - | - |
| UART receive | 1 | 2 | 3 | 1 | - | - | - |
| SPI controller | 4 | 2 | 6 | 1 | - | - | - |
| SPI target | 4 | 1 | 5 | 1 | - | - | - |
| I2C controller, write and read | 2 | 3 | 7 | 1 | 1 | 9 | - |
| I2S audio out | 3 | 3 | 5 | 1 | - | - | - |
| WS2812 LED strip | 1 | 2 | 4 | 1 | 1 | 4 | - |
| 1-Wire controller | 1 | 4 | 6 | 1 | 1 | 8 | - |
| DMX512 lighting out | 1 | 2 | 2 | 1 | 1 | 5 | - |
| PS/2 keyboard in | 2 | 3 | 2 | 1 | - | - | - |
| NEC infrared out | 1 | 4 | 6 | 1 | 1 | 8 | - |
| CAN frames out | 1 | 4 | 7 | 1 | 1 | 4 | 1 |
| CAN listener | 1 | 3 | 6 | 1 | 1 | 4 | - |
| DShot600 to a motor controller | 1 | 2 | 4 | 1 | 1 | 4 | - |
| Wiegand card reader in | 2 | 3 | 5 | 1 | - | - | - |
| DHT22 / DHT11 sensor | 1 | 4 | 4 | 1 | - | - | - |
| RS-485 / Modbus out | 2 | 2 | 3 | 1 | - | - | - |
| DALI lighting out | 1 | 2 | 7 | 1 | 1 | 5 | - |
| UART to SPI bridge, both ways | 6 | 6 | 12 | 3 | - | - | - |

Pins are 8 both ways, 6 out only and 4 in only. The units sit in two equal halves and a smaller
third block, which borrows its pins from the halves, and a protocol has to fit in one of the
three. Any two of the 18 single protocols fit at once, 815 of the 816 sets of three, and about 98%
of the sets of four and 94% of the sets of five, from 300 random ones (`python3 test/protocols.py`).

All of these run in simulation; none has been tried on a real device yet.

Not done yet: I2C repeated start and clock stretching; I2C target role.

Push to GitHub for the full flow: GDS, precheck, gate level test, viewer.
