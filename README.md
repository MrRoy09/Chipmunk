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
| `test/fabric_config.py` | example: SPI, I2C and UART on one chip at once |
| `test/ws2812_config.py` | example: a WS2812 LED strip, a protocol the units were not designed for |
| `test/spi_target_config.py` | example: SPI target, up to 4 MHz |
| `test/i2s_config.py` | example: I2S audio out, 16-bit stereo |
| `test/onewire_config.py` | example: 1-Wire controller for a DS18B20 thermometer |
| `test/bridge_config.py` | example: UART to SPI adapter, both ways, with no host after setup |
| `test/can_config.py` | example: CAN data frames out, with bit stuffing and CRC |
| `test/can_listen_config.py` | example: CAN listener; fits on the chip next to the sender |
| `test/*_tb.sv` | unit tests (iverilog); `test/test.py` tests the chip through its pins (cocotb) |
| `src/uart_tx.sv`, `formal/` | a fixed UART transmitter with a proof; the reference for `uart_units_tb`, not on the chip |

```bash
make lint          # verilator -Wall
make -j4 unit      # unit tests, side by side
make sim           # chip-level tests (creates test/.venv with uv on first run)
make test          # all of the above
make formal        # bounded proof of uart_tx (docker: hdlc/formal:all)
make area          # logic loop check, cells and area (docker: hdlc/yosys)
```

Current size (`make area`): about 285,000 um^2 before place and route, 23% of the 8x4 tiles.

Not done yet: I2C repeated start and clock stretching; I2C target role; timing at 60 MHz after layout.

Push to GitHub for the full flow: GDS, precheck, gate level test, viewer.
