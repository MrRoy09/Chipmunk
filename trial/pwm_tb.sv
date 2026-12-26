// Lets trial/pwm.py run and changes its duty cycle twice.
`default_nettype none
`timescale 1ns / 1ps

module pwm_tb;
  `include "wires.svh"
  integer fd, r, i, m;
  reg [1023:0] path;
  reg [15:0] a, v;
  initial begin
    ext_oe[0] = 1;
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(520000);
    for (m = 0; m < 2; m = m + 1) begin
      for (i = 0; i < 2; i = i + 1) begin r = $fscanf(fd, "%h\n", a); r = $fscanf(fd, "%h\n", v); set(a[10:0], v[7:0]); end
      pause(500000);
    end
    $finish;
  end
endmodule
