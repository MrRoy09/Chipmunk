// A card reader into test/wiegand_config.py: several lengths, pulse widths and speeds. The
// first number comes with real times, the rest 25 times faster to save time.
`default_nettype none
`timescale 1ns / 1ps

module wiegand_tb;
  reg d0 = 1, d1 = 1;
  wire [7:0] pads = {2'b11, d1, d0, 4'hF};
  `include "bench.svh"
  always @(negedge clk) if (pad_oe != 0) $fatal(1, "a listener drives the wires");

  reg [63:0] v;
  reg [7:0] b;
  integer r, i, n, width, gap;
  initial begin
    setup;
    for (r = 0; r < 9; r = r + 1) begin
      case (r % 5) 0: n = 26; 1: n = 34; 2: n = 37; 3: n = 32; default: n = 8 + $urandom_range(55); endcase
      v = r == 5 ? 64'd0 : r == 6 ? '1 : {$urandom, $urandom};
      if (r == 1) begin set(11'h100, 8'h5F); set(11'h101, 8'h09); end  // CNT 6: 40 us instead of 1 ms
      width = r == 0 ? 50000 : 1000 + $urandom_range(4000);
      gap = r == 0 ? 250000 : 10000 + $urandom_range(80000);
      for (i = n - 1; i >= 0; i = i - 1) begin
        if (v[i]) d1 = 0; else d0 = 0;
        #width {d0, d1} = 2'b11;
        #gap;
        if (r == 0 && i == 11) #4500000;  // just short of the end of a number
      end
      #((r == 0 ? 5200000 : 210000) - gap);
      @(negedge clk);
      for (i = 0; i < n / 8; i = i + 1) begin
        take(2, b);
        if (b !== 8'(v >> (n - 8 - 8 * i))) $fatal(1, "%0d bits, byte %0d: %h", n, i, b);
      end
      take(2, b);
      if (b !== v[7:0]) $fatal(1, "%0d bits: the last 8 are %h, want %h", n, b, v[7:0]);
      if (!rx_empty[2]) $fatal(1, "%0d bits: too many bytes", n);
    end
    #1000000 if (!rx_empty[2]) $fatal(1, "a byte out of nowhere");
    $display("wiegand: PASS (%0d numbers of 8 to 63 bits)", r);
    $finish;
  end
endmodule
