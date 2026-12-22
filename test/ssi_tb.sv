// An SSI encoder on test/ssi_config.py: it holds its position at the first falling clock and
// gives one more bit at every rising one.
`default_nettype none
`timescale 1ns / 1ps

module ssi_tb;
  reg data = 1;
  wire [7:0] pads = {6'h3F, data, 1'b1};
  `include "bench.svh"
  wire clock = !pad_oe[0] || pad_out[0];

  reg [24:0] position, held;
  integer n = 0, late;
  realtime last = 0;
  always @(negedge clock) if (rst_n) begin
    if ($realtime - last > 20000) begin held = position; n = 0; end  // rested: a new reading
    else if ($realtime - last < 900) $fatal(1, "clock high for %0.0f ns", $realtime - last);
    last = $realtime;
  end
  always @(posedge clock) if (rst_n && $time > 1000) begin
    if ($realtime - last < 900) $fatal(1, "clock low for %0.0f ns", $realtime - last);
    last = $realtime;
    n = n + 1;
    #(late) data = n <= 25 ? held[25-n] : 1'b0;
    if (n == 32) #20000 data = 1;
  end

  reg [31:0] got;
  reg [7:0] v;
  integer r, i;
  initial begin
    setup;
    #30000 if (n != 0 || clock !== 1) $fatal(1, "not resting high");
    for (r = 0; r < 60; r = r + 1) begin
      position = $urandom; late = 50 + $urandom_range(700);
      @(negedge clk);
      for (i = 0; i < 4; i = i + 1) send(0, $urandom);
      repeat (4) @(negedge clk);
      pulse_go(0);
      #10000 position = $urandom;  // the shaft turns on
      #90000 @(negedge clk);
      for (i = 3; i >= 0; i = i - 1) begin take(0, v); got[8*i+:8] = v; end
      if (got[31] !== 1 || got[30:6] !== held) $fatal(1, "reading %0d: %h, want %h", r, got[30:6], held);
      if (n != 32) $fatal(1, "%0d clocks", n);
    end
    $display("ssi: PASS (%0d readings)", r);
    $finish;
  end
endmodule
