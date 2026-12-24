// Measures the pulses of test/servo_config.py, with the frame shortened from 20 to 3 ms.
`default_nettype none
`timescale 1ns / 1ps

module servo_tb;
  wire [7:0] pads = 8'hFF;
  `include "bench.svh"
  wire line = pad_oe[0] && pad_out[0];
  realtime up = 0, high = 0, frame = 0;
  integer n = 0;
  realtime tick = 0, edge_at = 0;  // the simulated clock is rounded to 1 ps
  always @(posedge clk) begin tick = $realtime - edge_at; edge_at = $realtime; end
  always @(posedge line) begin frame = $realtime - up; up = $realtime; n = n + 1; end
  always @(negedge line) high = $realtime - up;

  integer r, us;
  initial begin
    setup;
    if (dut.g_block[0].u.g_cnt[1].u.period !== 16'd19999) $fatal(1, "not 20 ms");
    set(10'd8, 8'hB7); set(10'd9, 8'h0B);  // CNT 1: 3000 us
    for (r = 0; r < 5; r = r + 1) begin
      us = r == 0 ? 1500 : r == 1 ? 1000 : r == 2 ? 2000 : 500 + $urandom_range(2000);
      @(posedge line) #100;
      if (r) begin set(10'd18, 8'((65536 - us) & 255)); set(10'd19, 8'((65536 - us) >> 8)); end
      @(posedge line) @(negedge line) #1;
      if (high < 60 * tick * us - 1 || high > 60 * tick * us + 1) $fatal(1, "pulse of %0.1f us, want %0d", high / 1000, us);
      if (frame < 3000 * 60 * tick - 1 || frame > 3000 * 60 * tick + 1) $fatal(1, "frame of %0.1f us", frame / 1000);
    end
    $display("servo: PASS (%0d widths to 1 us)", r);
    $finish;
  end
endmodule
