// Self-check for glue: every input against many tables, and y fed back.
`default_nettype none
`timescale 1ns / 1ps

module glue_tb;
  reg clk = 0, rst_n = 0;
  reg [15:0] lut = 16'hFFFF;
  reg [3:0] in = 0;
  wire y;
  integer t, i;

  always #5 clk = ~clk;

  glue dut (.*);

  initial begin
    repeat (2) @(negedge clk);
    if (y !== 1'b0) $fatal(1, "reset");
    rst_n = 1;
    // One-hot tables prove each entry is reached by exactly its own input.
    for (t = 0; t < 16; t = t + 1)
      for (i = 0; i < 16; i = i + 1) begin
        lut = 16'd1 << t; in = i[3:0];
        #1 if (i > 0 && y !== (i - 1 == t)) $fatal(1, "changed without a clock t=%0d i=%0d", t, i);
        @(negedge clk);
        if (y !== (i == t)) $fatal(1, "t=%0d i=%0d y=%b", t, i, y);
      end
    $display("glue: PASS (every entry, one clock delay)");
    $finish;
  end
endmodule
