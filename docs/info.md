## How it works

A UART transmitter, the first block of a programmable protocol emulator. A byte
on `ui_in` is latched on a one-cycle strobe on `uio_in[0]` and shifted out of
`uo_out[0]` as 8N1: one low start bit, eight data bits LSB first, one high stop
bit, each held for `CLOCK_HZ / BAUD` cycles (520 at 60 MHz / 115200). The line
idles high. `uo_out[1]` is high while a frame is in flight; strobes during that
time are ignored. Nothing is transmitted while `ena` is low.

## How to test

`make sim` runs cocotb tests against the RTL (idle level, framing and bit period
for several bytes, strobe-while-busy, `ena` gating); CI runs the same tests on
the gate level netlist. `make formal` proves the tx pin matches a reference
8N1 model on every cycle for all data and strobe timings (bounded, 60 cycles).

On hardware: clock at 60 MHz, pulse `rst_n` low, put a byte on `ui_in`, pulse
`uio_in[0]` for one clock, read `uo_out[0]` with a 115200 8N1 receiver.

## External hardware

A 3.3V USB-serial adapter or logic analyser on `uo_out[0]`.
