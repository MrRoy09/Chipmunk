// A TAP for the chip as JTAG controller whose registers come from a script. +scans= has for each scan:
// how many bytes, the TMS and the TDI bytes, is it the instruction register, its length, the value that
// must arrive, the value it gives. 0 ends it. Wires: 0 TCK, 1 TDI, 2 TMS, 3 TDO (in1).
`default_nettype none
`timescale 1ns / 1ps
`define WATCH {4'b1111, ins[1], pads[2:0]}

module jtag_script_tb;
  `include "wires.svh"
  wire tck = pads[0], tdi = pads[1], tms = pads[2];
  initial ext_oe[0] = 1;  // TCK has a resistor to ground, as on any JTAG plug
  localparam [3:0] RESET = 0, IDLE = 1, SEL_DR = 2, CAP_DR = 3, SHIFT_DR = 4, EXIT1_DR = 5, PAUSE_DR = 6, EXIT2_DR = 7,
                   UPDATE_DR = 8, SEL_IR = 9, CAP_IR = 10, SHIFT_IR = 11, EXIT1_IR = 12, PAUSE_IR = 13, EXIT2_IR = 14, UPDATE_IR = 15;
  reg [3:0] state = IDLE;
  reg [63:0] want, gives, sr, gave;
  integer bits, clocks = 0, updates = 0, is_ir;
  always @(posedge tck) begin
    gave[clocks % 64] = ins[1]; clocks = clocks + 1;
    case (state)
      CAP_DR, CAP_IR: begin
        if ((state == CAP_IR) != is_ir) $fatal(1, "the wrong register");
        sr = gives;
      end
      SHIFT_DR, SHIFT_IR: begin sr = sr >> 1; sr[bits-1] = tdi; end
      UPDATE_DR, UPDATE_IR: begin
        if (sr !== want) $fatal(1, "scan %0d: %h arrived, want %h", updates, sr, want);
        updates = updates + 1;
      end
      default: ;
    endcase
    case (state)
      RESET: state = tms ? RESET : IDLE;
      IDLE, UPDATE_DR, UPDATE_IR: state = tms ? SEL_DR : IDLE;
      SEL_DR: state = tms ? SEL_IR : CAP_DR;
      CAP_DR, SHIFT_DR: state = tms ? EXIT1_DR : SHIFT_DR;
      EXIT1_DR: state = tms ? UPDATE_DR : PAUSE_DR;
      PAUSE_DR: state = tms ? EXIT2_DR : PAUSE_DR;
      EXIT2_DR: state = tms ? UPDATE_DR : SHIFT_DR;
      SEL_IR: state = tms ? RESET : CAP_IR;
      CAP_IR, SHIFT_IR: state = tms ? EXIT1_IR : SHIFT_IR;
      EXIT1_IR: state = tms ? UPDATE_IR : PAUSE_IR;
      PAUSE_IR: state = tms ? EXIT2_IR : PAUSE_IR;
      EXIT2_IR: state = tms ? UPDATE_IR : SHIFT_IR;
    endcase
  end
  always @(negedge tck) #20 ins[1] = state == SHIFT_DR || state == SHIFT_IR ? sr[0] : 1'b1;

  integer fd, r, n, i, scans = 0;
  reg [1023:0] path;
  reg [7:0] b;
  initial begin
    setup;
    if (!$value$plusargs("scans=%s", path)) $fatal(1, "need +scans=file");
    fd = $fopen(path, "r");
    r = $fscanf(fd, "%h\n", n);
    while (n != 0) begin
      pause(20000);
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", b); send(1, b); end
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", b); send(0, b); end
      r = $fscanf(fd, "%h\n", is_ir); r = $fscanf(fd, "%h\n", bits); r = $fscanf(fd, "%h\n", want); r = $fscanf(fd, "%h\n", gives);
      clocks = 0;
      pulse_go(0);
      pause(n * 1700 + 2000);
      for (i = 0; i < n; i = i + 1) begin
        take(0, b);
        if (b !== gave[8*i+:8]) $fatal(1, "scan %0d byte %0d: the chip has %h, TDO gave %h", scans, i, b, gave[8*i+:8]);
      end
      scans = scans + 1;
      if (clocks != 8 * n || updates != scans || state !== IDLE) $fatal(1, "scan %0d: %0d clocks, state %0d", scans, clocks, state);
      r = $fscanf(fd, "%h\n", n);
    end
    $display("%0d scans; the TAP has every bit and the chip stored every TDO bit", scans);
    $finish;
  end
endmodule
