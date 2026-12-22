// A BiSS-C encoder with 26 bits on test/biss_config.py: it changes SLO after rising clocks and
// takes a varying time to get its position ready.
`default_nettype none
`timescale 1ns / 1ps

module biss_tb;
  reg slo = 1;
  wire [7:0] pads = {6'h3F, slo, 1'b1};
  `include "bench.svh"
  wire ma = !pad_oe[0] || pad_out[0];
  reg [25:0] position;
  reg [1:0] flags;
  reg [5:0] crc;
  reg [35:0] frame;  // start, 0, position, error, warning (both low if all is not well), crc
  integer n = 0, busy, late, i, k, r;
  realtime last = 0;
  always @(ma) if (rst_n && $time > 1000) begin
    if (n && $realtime - last < 450) $fatal(1, "half a clock of %0.0f ns", $realtime - last);
    last = $realtime;
  end
  always @(posedge ma) if (rst_n && $time > 1000) begin
    n = n + 1;
    // The second rising clock starts the acknowledge
    #(late) slo = n < 2 ? 1'b1 : n < 2 + busy ? 1'b0 : n < 2 + busy + 36 ? frame[35-(n-2-busy)] : 1'b0;
  end
  reg [63:0] got;
  reg [7:0] v;
  initial begin
    setup;
    #5000 if (n != 0 || ma !== 1) $fatal(1, "not resting high");
    for (r = 0; r < 60; r = r + 1) begin
      position = $urandom; flags = $urandom; busy = 1 + $urandom_range(19); late = 20 + $urandom_range(300);
      crc = 0;
      for (i = 27; i >= 0; i = i - 1) begin
        k = i > 1 ? position[i-2] : flags[i];
        crc = {crc[4:0], 1'b0} ^ (crc[5] ^ k[0] ? 6'h03 : 6'h00);
      end
      frame = {2'b10, position, flags, ~crc};
      n = 0;
      @(negedge clk);
      for (i = 0; i < 8; i = i + 1) send(0, 0);
      repeat (4) @(negedge clk);
      pulse_go(0);
      #70000 @(negedge clk);
      for (i = 7; i >= 0; i = i - 1) begin take(0, v); got[8*i+:8] = v; end
      if (n != 64) $fatal(1, "%0d clocks", n);
      slo = 1;
      i = 63;
      while (got[i]) i = i - 1;
      while (!got[i]) i = i - 1;
      for (k = 0; k < 36; k = k + 1) if (got[i-k] !== frame[35-k]) $fatal(1, "reading %0d: bit %0d", r, k);
      if (r < 20) $display("biss-reading %h %0d %b", got, position, flags);
      #40000;
    end
    $display("biss: PASS (%0d readings)", r);
    $finish;
  end
endmodule
