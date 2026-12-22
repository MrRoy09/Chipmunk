// A DALI lamp on test/dali_config.py. The first frame runs at the real 1200 baud, the rest
// 50 times faster.
`default_nettype none
`timescale 1ns / 1ps

module dali_tb;
  wire [7:0] pads = 8'hFF;
  `include "bench.svh"
  wire line = pad_out[0];

  realtime half = 25000 * CLK, last = 0;
  integer edges = 0, r, i, wrong;
  always @(line) if (rst_n && pad_oe[0]) begin  // one or two halves between any two edges: no glitch
    if (edges > 0) begin
      if (!(($realtime - last > 0.98 * half && $realtime - last < 1.02 * half)
         || ($realtime - last > 1.98 * half && $realtime - last < 2.02 * half)))
        $fatal(1, "edge %0d after %0.2f halves", edges, ($realtime - last) / half);
    end
    last = $realtime;
    edges = edges + 1;
  end

  reg [16:0] got;
  reg [15:0] v;
  reg first;
  initial begin
    setup;
    pulse_go(0);  // nothing queued: nothing may happen
    #(3 * half) if (edges != 0 || line !== 1 || !pad_oe[0]) $fatal(1, "not quiet after go with an empty FIFO");
    for (r = 0; r < 24; r = r + 1) begin
      if (r == 1) begin
        set(10'd0, 8'hF3); set(10'd1, 8'h01);  // CNT 0: 500 clocks
        half = 500 * CLK;
      end
      v = r == 1 ? 16'h0000 : r == 2 ? 16'hFFFF : 16'($urandom);
      edges = 0;
      @(negedge clk) send(0, v[15:8]); send(0, v[7:0]);
      if (r % 2) #(5.3 * half);  // queued long before go
      if (line !== 1) $fatal(1, "started before go");
      @(negedge clk) pulse_go(0);
      @(negedge line);
      #(half / 2);
      for (i = 16; i >= 0; i = i - 1) begin
        first = line; #half;
        if (line === first) $fatal(1, "frame %0d bit %0d: no edge in the middle", r, i);
        got[i] = line; #half;
      end
      if (got !== {1'b1, v}) $fatal(1, "frame %0d: %b, want 1 and %b", r, got, v);
      for (i = 0; i < 6; i = i + 1) begin
        if (line !== 1) $fatal(1, "not at rest after the frame");
        #half;
      end
    end
    $display("dali: PASS (%0d frames, no glitches)", r);
    $finish;
  end
endmodule
