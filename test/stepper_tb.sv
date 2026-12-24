// Counts the steps of test/stepper_config.py and checks their timing and the direction.
`default_nettype none
`timescale 1ns / 1ps

module stepper_tb;
  wire [7:0] pads = 8'hFF;
  `include "bench.svh"
  wire step = pad_oe[0] && pad_out[0], dir = pad_oe[1] && pad_out[1];
  integer n = 0, r, steps, half, forward;
  realtime last = 0;
  always @(step) if (rst_n && $time > 20000) begin
    if (n && $realtime - last < 16.6 * half) $fatal(1, "half a step of %0.0f ns", $realtime - last);
    if (n && $realtime - last > 16.8 * half) $fatal(1, "half a step of %0.0f ns", $realtime - last);
    last = $realtime;
    if (step) n = n + 1;
  end
  initial begin
    half = 3000;
    setup;
    #20000 if (n != 0 || step !== 0 || dir !== 1) $fatal(1, "moved without go");
    for (r = 0; r < 14; r = r + 1) begin
      steps = r == 0 ? 200 : r == 1 ? 1 : r == 2 ? 300 : 1 + $urandom_range(150);
      half = r == 0 ? 3000 : 60 + $urandom_range(300);
      forward = r == 0 ? 1 : $urandom_range(1);
      if (r) begin
        set(10'h0, 8'((half - 1) & 255)); set(10'h1, 8'((half - 1) >> 8));
        set(10'h8, 8'((steps - 1) & 255)); set(10'h9, 8'((steps - 1) >> 8));
        set(11'hB5, 8'(forward));
      end
      n = 0;
      @(negedge clk) pulse_go(0);
      #(steps * half * 2 * CLK + 50000);
      if (n != steps || step !== 0) $fatal(1, "move %0d: %0d steps, want %0d", r, n, steps);
      if (dir !== forward[0]) $fatal(1, "wrong way");
    end
    $display("stepper: PASS (%0d moves)", r);
    $finish;
  end
endmodule
