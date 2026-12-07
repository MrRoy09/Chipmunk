![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# Chipmunk: a protocol emulator fabric for the Jane Street ASIC contest

SystemVerilog on the [Tiny Tapeout](https://tinytapeout.com) template (IHP CMOS5L, `ttihp27a` shuttle, 8x4 tiles, 60 MHz).
Rules: https://blog.janestreet.com/protocol-emulator-asic-competition/

| path | what |
| --- | --- |
| `src/uart_tx.sv` | 8N1 UART transmitter, `CYCLES_PER_BIT` parameter |
| `src/tt_um_mrroy09_chipmunk.sv` | TT top level: pins, `rst_n`, `ena` gating, `CLOCK_HZ`/`BAUD` |
| `test/` | cocotb tests (pins only, so they also run on the gate level netlist) |
| `formal/` | SymbiYosys BMC against a reference 8N1 model |
| `synth/area.sh` | yosys + CMOS5L liberty cell count and area |

```bash
make lint     # verilator -Wall
make sim      # cocotb (creates test/.venv with uv on first run)
make test     # lint + sim
make formal   # bounded proof, ~40s (docker: hdlc/formal:all)
make area     # cells + area, 20 ns target (docker: hdlc/yosys)
```

Retarget clock/baud by editing the `CLOCK_HZ`/`BAUD` parameters in
`src/tt_um_mrroy09_chipmunk.sv` (the tests read them from there) and `clock_hz` in `info.yaml`.

Formal runs the shipped `src/uart_tx.sv` at 4 cycles/bit so a full frame fits in
the bound. Checked non-vacuous: changing the bit period to `CYCLES_PER_BIT - 2`
makes it fail at step 0. Redo that check whenever you add a property.

Current numbers (`make area`): 136 cells, 2,195 um^2 on CMOS5L before place and route.

Push to GitHub for the full flow: GDS, precheck, gate level test, viewer.
