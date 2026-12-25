// A TAP for the chip as JTAG controller: 4 bits of instruction, IDCODE (1110) and BYPASS.
// Wires: 0 TCK, 1 TDI, 2 TMS, 3 TDO (in1). The chip must have stored every TDO bit.
`default_nettype none
`timescale 1ns / 1ps
`define WATCH {4'b1111, ins[1], pads[2:0]}

module jtag_tb;
  `include "wires.svh"
  wire tck = pads[0], tdi = pads[1], tms = pads[2];
  initial ext_oe[0] = 1;  // TCK has a resistor to ground, as on any JTAG plug
  localparam [3:0] RESET = 0, IDLE = 1, SEL_DR = 2, CAP_DR = 3, SHIFT_DR = 4, EXIT1_DR = 5, PAUSE_DR = 6, EXIT2_DR = 7,
                   UPDATE_DR = 8, SEL_IR = 9, CAP_IR = 10, SHIFT_IR = 11, EXIT1_IR = 12, PAUSE_IR = 13, EXIT2_IR = 14, UPDATE_IR = 15;
  reg [3:0] state = IDLE, ir = 4'hF, ir_shift;
  reg [31:0] dr;
  reg [127:0] gave;
  integer clocks = 0;
  always @(posedge tck) begin
    gave[clocks] = ins[1]; clocks = clocks + 1;
    if ($test$plusargs("show")) $display("clock %0d at %0.0f: state %0d tms %b tdi %b tdo %b", clocks - 1, $realtime, state, tms, tdi, ins[1]);
    case (state)
      CAP_DR: dr = ir == 4'hE ? 32'h4BA00477 : 32'b0;
      SHIFT_DR: dr = ir == 4'hE ? {tdi, dr[31:1]} : {31'b0, tdi};
      CAP_IR: ir_shift = 4'b0001;
      SHIFT_IR: ir_shift = {tdi, ir_shift[3:1]};
      UPDATE_IR: ir = ir_shift;
      RESET: ir = 4'hE;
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
  always @(negedge tck) #20 ins[1] = state == SHIFT_DR ? dr[0] : state == SHIFT_IR ? ir_shift[0] : 1'b1;

  integer fd, r, n, i, s, at = 0;
  reg [1023:0] path;
  reg [7:0] b, tms_bytes[8];
  initial begin
    setup;
    if (!$value$plusargs("scans=%s", path)) $fatal(1, "need +scans=file");
    fd = $fopen(path, "r");
    for (s = 0; s < 2; s = s + 1) begin
      pause(20000);
      r = $fscanf(fd, "%h\n", n);
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", b); send(1, b); end
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", b); send(0, b); end
      pulse_go(0);
      pause(n * 1700 + 2000);
      for (i = 0; i < n; i = i + 1) begin
        take(0, b);
        if (b !== gave[at+:8]) $fatal(1, "scan %0d byte %0d: the chip has %h, TDO gave %h", s, i, b, gave[at+:8]);
        at = at + 8;
      end
    end
    if (clocks != at || ir !== 4'hE || state !== IDLE) $fatal(1, "%0d clocks, instruction %h, state %0d", clocks, ir, state);
    $display("2 scans, %0d clocks; the chip stored every TDO bit", clocks);
    $finish;
  end
endmodule
