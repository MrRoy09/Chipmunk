// A Modbus server for the chip as client. +messages= has, twice: a request for the chip to send
// and the answer that the server gives 4 characters after it. The chip must take in every byte.
// Wire 0 is the chip's data, wire 1 its driver enable, wire 2 the server's data (in0).
`default_nettype none
`timescale 1ns / 1ps
`define WATCH {5'b11111, ins[0], pads[1:0]}

module modbus_tb;
  `include "wires.svh"
  localparam realtime BIT = 520 * CLK;  // 115200 baud
  integer fd, r, t, n, i, j, got;
  reg [1023:0] path;
  reg [7:0] b, answer[16];
  initial begin
    setup;
    if (!$value$plusargs("messages=%s", path)) $fatal(1, "need +messages=file");
    fd = $fopen(path, "r");
    for (t = 0; t < 2; t = t + 1) begin
      pause(500000);
      r = $fscanf(fd, "%h\n", n);
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", b); send(0, b); end
      pulse_go(0);
      wait (pads[1]);
      wait (!pads[1]);  // the chip has let go of the bus
      #(44 * BIT);
      r = $fscanf(fd, "%h\n", n);
      got = 0;
      for (i = 0; i < n; i = i + 1) begin
        r = $fscanf(fd, "%h\n", answer[i]);
        ins[0] = 0; #(BIT);
        for (j = 0; j < 8; j = j + 1) begin ins[0] = answer[i][j]; #(BIT); end
        ins[0] = 1; #(2 * BIT);
        @(negedge clk);
        while (!rx_empty[1]) begin  // the host reads as the bytes come
          take(1, b);
          if (b !== answer[got]) $fatal(1, "answer %0d byte %0d: the chip has %h, the server sent %h", t, got, b, answer[got]);
          got = got + 1;
        end
      end
      if (got != n) $fatal(1, "the chip has %0d of %0d bytes", got, n);
    end
    pause(500000);
    $display("the chip sent 2 requests and took in both answers");
    $finish;
  end
endmodule
