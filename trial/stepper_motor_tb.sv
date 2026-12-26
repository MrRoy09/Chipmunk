// Two moves for test/stepper_config.py. +script= has five register writes for each.
`default_nettype none
`timescale 1ns / 1ps

module stepper_motor_tb;
  `include "wires.svh"
  integer fd, r, i, m, steps = 0;
  reg [1023:0] path;
  reg [15:0] a, v;
  always @(posedge pads[0]) if (rst_n) steps = steps + 1;
  initial begin
    ext_oe[0] = 1;
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    for (m = 0; m < 2; m = m + 1) begin
      for (i = 0; i < 5; i = i + 1) begin r = $fscanf(fd, "%h\n", a); r = $fscanf(fd, "%h\n", v); set(a[10:0], v[7:0]); end
      pause(50000);
      pulse_go(0);
      pause(1200000);
    end
    if (steps != 15) $fatal(1, "%0d steps", steps);
    $display("%0d steps", steps);
    $finish;
  end
endmodule
