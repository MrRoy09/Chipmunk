// For settings that only send: pushes the bytes of +bytes= to lane 0 as fast as the FIFO takes
// them, as a host would, and stops when all are out. With +go it gives GO 0 once the FIFO is
// full or has them all. With +low the wire has a resistor to ground instead of to the supply.
`default_nettype none
`timescale 1ns / 1ps

module player_tb;
  `include "wires.svh"
  integer fd, r, n = 0;
  reg [1023:0] path;
  reg [7:0] b;
  initial begin
    if ($test$plusargs("low")) ext_oe[0] = 1;
    setup;
    if (!$value$plusargs("bytes=%s", path)) $fatal(1, "need +bytes=file");
    fd = $fopen(path, "r");
    while ($fscanf(fd, "%h\n", b) == 1) begin
      @(negedge clk);
      send(0, b);
      n = n + 1;
      if (n == 8 && $test$plusargs("go")) pulse_go(0);
    end
    if (n < 8 && $test$plusargs("go")) pulse_go(0);
    while (!tx_empty[0]) @(negedge clk);
    pause(2000000);
    $display("played %0d bytes", n);
    $finish;
  end
endmodule
