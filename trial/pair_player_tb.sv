// For test/pair_config.py: pushes the bytes of +zero= and +one= to lanes 0 and 1, as many in each.
`default_nettype none
`timescale 1ns / 1ps

module pair_player_tb;
  `include "wires.svh"
  integer fd[2], r, n = 0, tail = 1000;
  reg [1023:0] path;
  reg [7:0] a, b;
  initial begin
    if ($test$plusargs("low")) ext_oe[1:0] = 2'b11;
    setup;
    if (!$value$plusargs("zero=%s", path)) $fatal(1, "need +zero=file");
    fd[0] = $fopen(path, "r");
    if (!$value$plusargs("one=%s", path)) $fatal(1, "need +one=file");
    fd[1] = $fopen(path, "r");
    while ($fscanf(fd[0], "%h\n", a) == 1 && $fscanf(fd[1], "%h\n", b) == 1) begin
      send(0, a); send(1, b);
      n = n + 1;
    end
    while (tx_empty[1:0] != 2'b11) @(negedge clk);
    r = $value$plusargs("tail=%d", tail);
    pause(tail * 1000.0);
    $display("played %0d bytes on each wire", n);
    $finish;
  end
endmodule
