// For settings that only send: messages, each with a GO. +script= has a list: how many bytes to
// lane 0, the bytes, then how many us to wait after the last one has left the FIFO. FFFF ends it.
// GO 0 comes once the FIFO is full or has the whole message; with +first it comes before the bytes.
// +gap: the host is late with every byte, which leaves a gap of a byte. +low: pin0 has a resistor to ground.
// Wire 7 is what an infrared receiver module makes of pin0: low while there is light on and off.
`default_nettype none
`timescale 1ns / 1ps
`define WATCH {ir, pads[6:0]}

module frames_tb;
  reg ir = 1;
  `include "wires.svh"
  realtime lit = 0;
  always @(posedge pads[0]) lit = $realtime;
  always @(posedge pads[0]) if (rst_n && ir) begin
    ir = 0; #1;
    while ($realtime - lit < 40000) #(40001 - ($realtime - lit));
    ir = 1;
  end
  integer fd, r, n, i, us, count = 0;
  reg [1023:0] path;
  reg [7:0] b;
  initial begin
    ext_oe[0] = $test$plusargs("low");
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(100000);
    r = $fscanf(fd, "%h\n", n);
    while (n != 16'hFFFF) begin
      if ($test$plusargs("first")) pulse_go(0);
      for (i = 0; i < n; i = i + 1) begin
        r = $fscanf(fd, "%h\n", b);
        if ($test$plusargs("gap") && i > 0) begin while (!tx_empty[0]) @(negedge clk); pause(50000); end
        send(0, b);
        if (i == 7 && !$test$plusargs("first")) pulse_go(0);
      end
      if (n < 8 && !$test$plusargs("first")) pulse_go(0);
      while (!tx_empty[0]) @(negedge clk);
      r = $fscanf(fd, "%h\n", us);
      pause(us * 1000.0);
      count = count + 1;
      r = $fscanf(fd, "%h\n", n);
    end
    $display("%0d messages", count);
    $finish;
  end
endmodule
