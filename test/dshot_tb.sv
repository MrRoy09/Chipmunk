// A motor controller on test/dshot_config.py. It checks every pulse against DShot600.
`default_nettype none
`timescale 1ns / 1ps

module dshot_tb;
  wire [7:0] pads = 8'hFF;
  `include "bench.svh"
  wire line = pad_oe[0] && pad_out[0];

  realtime up = 0, high;
  reg [15:0] got;
  integer nbits = 0, r;
  always @(posedge line) begin
    if (nbits > 0 && ($realtime - up < 1650 || $realtime - up > 1684)) $fatal(1, "bit %0d took %0.0f ns", nbits, $realtime - up);
    up = $realtime;
  end
  always @(negedge line) if (rst_n) begin
    high = $realtime - up;  // nominal 625 and 1250
    if ((high < 590 || high > 660) && (high < 1190 || high > 1310)) $fatal(1, "bit %0d high for %0.0f ns", nbits, high);
    got = {got[14:0], high > 900};
    nbits = nbits + 1;
  end

  reg [15:0] v;
  initial begin
    setup;
    pulse_go(0);  // nothing queued: nothing may happen
    #10000 if (nbits != 0 || line !== 0 || !pad_oe[0]) $fatal(1, "not quiet after go with an empty FIFO");
    for (r = 0; r < 200; r = r + 1) begin
      v = r == 0 ? 16'h0000 : r == 1 ? 16'hFFFF : 16'($urandom);
      nbits = 0;
      @(negedge clk) send(0, v[15:8]); send(0, v[7:0]);
      pulse_go(0);
      #(16 * 1667 + 2000);
      if (nbits != 16 || got !== v || line !== 0) $fatal(1, "frame %0d: %0d bits, %h, want %h", r, nbits, got, v);
    end
    $display("dshot: PASS (%0d frames, every pulse checked)", r);
    $finish;
  end
endmodule
