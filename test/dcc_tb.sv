// A locomotive decoder on test/dcc_config.py. It checks every half of every bit, also between
// packets. The first packet runs at real speed, the rest 10 times faster.
`default_nettype none
`timescale 1ns / 1ps

module dcc_tb;
  wire [7:0] pads = 8'hFF;
  `include "bench.svh"
  wire line = pad_oe[0] && pad_out[0];

  realtime unit = 1000, last = 0, high = 0, d;  // unit: what the decoder calls 1 us
  reg on = 0, bit_now;
  integer ones = 0, nbits = -1, npackets = 0, bytes = 0;  // nbits: since the preamble, -1 in it
  reg [7:0] got[8], sr;
  function is_one(input realtime t);
    if (t >= 52 * unit && t <= 64 * unit) is_one = 1;        // what a decoder has to take
    else if (t >= 90 * unit && t <= 10000 * unit) is_one = 0;
    else $fatal(1, "half a bit of %0.1f us", t / unit);
  endfunction
  always @(negedge line) if (on) begin high = $realtime - last; last = $realtime; end
  always @(posedge line) if (on) begin
    d = $realtime - last; last = $realtime;
    if (high > 0) begin
      bit_now = is_one(high);
      if (is_one(d) != bit_now) $fatal(1, "halves of %0.1f and %0.1f us", high / unit, d / unit);
      if (nbits < 0) begin
        if (bit_now) ones = ones + 1;
        else begin
          if (ones < 14) $fatal(1, "preamble of %0d", ones);
          nbits = 0; bytes = 0;
        end
      end else if (nbits < 8) begin sr = {sr[6:0], bit_now}; nbits = nbits + 1; end
      else begin
        got[bytes] = sr; bytes = bytes + 1; nbits = 0;
        if (bit_now) begin nbits = -1; ones = 1; npackets = npackets + 1; end
      end
    end
  end

  reg [7:0] p[4];
  reg [63:0] bits;
  integer r, i, len, total;
  task add(input integer count, input [7:0] v);
    begin bits = bits << count | v; total = total + count; end
  endtask
  initial begin
    setup;
    @(posedge line) last = $realtime; on = 1;
    #1500000 if (ones < 10 || nbits >= 0) $fatal(1, "no 1s without a packet");
    for (r = 0; r < 16; r = r + 1) begin
      if (r == 1) begin
        on = 0; high = 0; unit = 100;
        set(10'd0, 8'h5B); set(10'd1, 8'h01);  // CNT 0: 348 clocks
        #1500000 @(posedge line) last = $realtime; ones = 0; on = 1;
        #300000;
      end
      len = 3 + (r % 2);
      p[0] = $urandom; p[1] = r == 2 ? 8'h00 : 8'($urandom); p[2] = $urandom;
      p[len-1] = p[0] ^ p[1] ^ (len == 4 ? p[2] : 8'h00);
      bits = 16'hFFFF; total = 16;
      for (i = 0; i < len; i = i + 1) begin add(1, 0); add(8, p[i]); end
      add(1, 1);
      while (total % 8) add(1, 1);
      npackets = 0;
      @(negedge clk);
      for (i = total / 8 - 1; i >= 0; i = i - 1) send(0, bits[8*i+:8]);
      for (i = 0; i < 100 && npackets == 0; i = i + 1) #(232 * unit);
      #(1000 * unit);
      if (npackets != 1 || bytes != len) $fatal(1, "packet %0d: %0d packets, %0d bytes", r, npackets, bytes);
      for (i = 0; i < len; i = i + 1) if (got[i] !== p[i]) $fatal(1, "packet %0d byte %0d: %h, want %h", r, i, got[i], p[i]);
    end
    $display("dcc: PASS (%0d packets, every half bit checked)", r);
    $finish;
  end
endmodule
