// A LIN bus with the chip as commander: pin0 drives it low through a transceiver, in0 hears it.
// +script= has, twice: the bytes the chip queues, then those of the responder (none for a frame
// that the chip sends whole). RX FIFO 1 must get the break (as a 0) and every byte on the bus.
`default_nettype none
`timescale 1ns / 1ps
`define WATCH {7'h7F, ins[0]}

module lin_tb;
  `include "wires.svh"
  localparam realtime BIT = 3125 * CLK;
  reg low = 0;
  always @* ins[0] = pads[0] & ~low;
  integer fd, r, n, m, i, j, f, want_n, got = 0;
  reg [1023:0] path;
  reg [7:0] b, hb, q[32];
  always @(negedge clk) if (rst_n && !rx_empty[1]) begin
    take(1, hb);
    if (hb !== q[got]) $fatal(1, "frame %0d byte %0d: the chip has %h, want %h", f, got, hb, q[got]);
    got = got + 1;
  end
  initial begin
    setup;
    if (!$value$plusargs("script=%s", path)) $fatal(1, "need +script=file");
    fd = $fopen(path, "r");
    pause(20 * BIT);
    for (f = 0; f < 2; f = f + 1) begin
      got = 0; q[0] = 0; want_n = 1;
      pulse_go(0);
      r = $fscanf(fd, "%h\n", n);
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", b); q[want_n] = b; want_n = want_n + 1; send(0, b); end
      wait (tx_empty[0]);
      pause(12 * BIT);
      r = $fscanf(fd, "%h\n", m);
      for (i = 0; i < m; i = i + 1) begin
        r = $fscanf(fd, "%h\n", b); q[want_n] = b; want_n = want_n + 1;
        low = 1; #(BIT);
        for (j = 0; j < 8; j = j + 1) begin low = !b[j]; #(BIT); end
        low = 0; #(BIT);
      end
      pause(40 * BIT);
      if (got != want_n) $fatal(1, "frame %0d: %0d of %0d bytes", f, got, want_n);
    end
    $display("2 frames; the chip has every byte on the bus");
    $finish;
  end
endmodule
