// The chip as a PS/2 keyboard: the host queues two bytes for each code and says go. The
// computer here checks the clock (11 falling edges a code, 60 to 100 us apart, the data still
// around each) and, as a PC does, holds the clock low for a while after each byte. sigrok's
// decoder needs that: it shows a byte at the next falling edge and loses that edge.
`default_nettype none
`timescale 1ns / 1ps

module ps2_tb;
  `include "wires.svh"
  integer fd, r, edges = 0, codes = 0;
  reg [1023:0] path;
  reg [7:0] b;
  realtime last = 0;
  reg d;
  always @(negedge pads[0]) if (rst_n && !ext_oe[0]) begin
    if (edges % 11 != 0 && ($realtime - last < 60000 || $realtime - last > 100000)) $fatal(1, "clock edges %0.0f ns apart", $realtime - last);
    last = $realtime; edges = edges + 1; d = pads[1];
    #5000 if (pads[1] !== d) $fatal(1, "the data moved right after the clock fell");
  end
  always @(pads[1]) if (rst_n && $realtime - last > 35000 && !pads[0]) $fatal(1, "the data moved less than 5 us before the clock rose");
  initial begin
    setup;
    if (!$value$plusargs("bytes=%s", path)) $fatal(1, "need +bytes=file");
    fd = $fopen(path, "r");
    pause(200000);
    while ($fscanf(fd, "%h\n", b) == 1) begin
      send(0, b);
      r = $fscanf(fd, "%h\n", b); send(0, b);
      pulse_go(0);
      pause(1000000);
      codes = codes + 1;
      if (edges != 11 * codes || !pads[0] || !pads[1]) $fatal(1, "%0d clock edges after %0d codes", edges, codes);
      ext_oe[0] = 1; #100000 ext_oe[0] = 0;  // the computer takes the byte
      pause(100000);
    end
    $display("%0d codes, 11 clocks each", codes);
    $finish;
  end
endmodule
