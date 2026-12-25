// A 10BASE-T sender for test/ethernet_rx_config.py: frames with a clock that is off, edges that
// jitter, the shortest gap between frames, and link pulses. Every byte from the addresses to
// the checksum must arrive, and nothing else.
`default_nettype none
`timescale 1ns / 1ps

module ethernet_rx_tb;
  reg line = 0;                                  // RD+
  wire [7:0] pads = 8'hFF;
  `define INS {4'hF, !line}
  `include "bench.svh"

  reg [7:0] got[2048], body[2048];
  integer n = 0;
  always @(negedge clk)
    if (!rx_empty[0]) begin got[n] = rx_data[7:0]; n = n + 1; rx_pop = 6'd1; end
    else rx_pop = 0;

  realtime half, jitter;
  realtime now;  // the sender's own time, so that jitter does not add up
  task edge_to(input v);
    begin
      now = now + half;
      #(now + jitter * ($urandom_range(2000) / 1000.0 - 1.0) - $realtime) line = v;
    end
  endtask
  task send_bit(input b);  // a 1 is low, then high
    begin edge_to(!b); edge_to(b); end
  endtask
  task send_frame(input integer len);
    integer i, k;
    begin
      now = $realtime + 20;
      for (i = 0; i < len; i = i + 1)
        for (k = 0; k < 8; k = k + 1) send_bit(body[i][k]);
      edge_to(1);
      #300 line = 0;  // the end of a frame: high for 300 ns
    end
  endtask

  function [31:0] crc(input [31:0] c, input [7:0] v);
    integer i;
    begin
      crc = c;
      for (i = 0; i < 8; i = i + 1) crc = (crc >> 1) ^ (crc[0] ^ v[i] ? 32'hEDB88320 : 0);
    end
  endfunction
  reg [31:0] c;
  integer r, i, len, bytes = 0;
  initial begin
    setup;
    #2000;
    for (r = 0; r < 40; r = r + 1) begin
      len = r == 3 ? 1514 : 60 + $urandom_range(100);
      half = 50.0 * (1.0 + (r % 5 - 2) * 0.005);  // the sender's clock: exact, or 0.5% or 1% off
      jitter = 4 * (r % 3);  // each edge up to 0, 4 or 8 ns early or late
      c = '1;
      for (i = 0; i < 8; i = i + 1) body[i] = i == 7 ? 8'hD5 : 8'h55;
      for (i = 8; i < len + 8; i = i + 1) begin
        body[i] = r == 0 ? 8'h00 : r == 1 ? 8'hFF : r == 2 ? 8'hD5 : 8'($urandom);
        c = crc(c, body[i]);
      end
      for (i = 0; i < 4; i = i + 1) body[len+8+i] = ~c[8*i+:8];
      n = 0;
      #($urandom_range(16));  // any phase against the chip's clock
      send_frame(len + 12);
      #9300;  // with the 300 ns above, the shortest gap between frames
      if (n != len + 4) $fatal(1, "frame %0d: %0d bytes, want %0d", r, n, len + 4);
      for (i = 0; i < n; i = i + 1)
        if (got[i] !== body[i+8]) $fatal(1, "frame %0d byte %0d: %h, want %h", r, i, got[i], body[i+8]);
      bytes = bytes + n;
      if (r % 4 == 0) begin  // link pulses: 100 ns high
        repeat (3) begin #20000 line = 1; #100 line = 0; end
        #20000 if (n != len + 4) $fatal(1, "link pulses made %0d bytes", n - len - 4);
      end
    end
    $display("ethernet rx: PASS (%0d frames, %0d bytes, clocks up to 1%% apart, edges up to 8 ns off)", r, bytes);
    $finish;
  end
endmodule
