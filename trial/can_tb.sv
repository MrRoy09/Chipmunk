// A CAN bus with the chip (pin0 is TXD) and one other node, which acknowledges every frame of 4 data bytes.
`default_nettype none
`timescale 1ns / 1ps
`define WATCH {7'h7F, bus}

module can_tb;
  reg ack = 0;
  wire bus;
  `include "wires.svh"
  assign bus = pads[0] & ~ack;
  integer fd, r, n, i, bits, run, frames = 0;
  reg last, b;
  reg [1023:0] path;
  reg [7:0] v;
  initial begin
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(20000);
    r = $fscanf(fd, "%h\n", n);
    while (n != 16'hFFFF) begin
      for (i = 0; i < n; i = i + 1) begin
        r = $fscanf(fd, "%h\n", v);
        send(0, v);
        if (i == 7 || i == n - 1 && n < 8) pulse_go(0);
      end
      if (bus) @(negedge bus);
      #700; bits = 0; run = 0; last = 1;
      while (bits < 19 + 32 + 15 || run == 5) begin  // looks at 70% of each bit and drops the stuff bits
        b = bus;
        if (run == 5) begin
          if (b == last) $fatal(1, "frame %0d: six equal bits", frames);
          run = 1;
        end else begin
          bits = bits + 1;
          run = b == last ? run + 1 : 1;
        end
        last = b;
        #1000;
      end
      if (!bus) $fatal(1, "no CRC delimiter");
      #300 ack = 1; #1000 ack = 0;
      pause(12000);
      frames = frames + 1;
      r = $fscanf(fd, "%h\n", n);
    end
    $display("%0d frames, acknowledged", frames);
    $finish;
  end
endmodule
