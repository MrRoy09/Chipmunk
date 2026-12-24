// Any chip with JTAG on test/jtag_config.py: every TMS, TDI and TDO bit in the right clock.
`default_nettype none
`timescale 1ns / 1ps

module jtag_tb;
  reg tdo = 0;
  wire [7:0] pads = 8'hFF;
  `define INS {3'b111, tdo, 1'b1}
  `include "bench.svh"
  wire tck = pad_oe[0] && pad_out[0], tdi = pad_out[1], tms = pad_out[2];

  reg [127:0] saw_tms, saw_tdi, gave;
  integer n = 0;
  realtime edge_at = 0;
  always @(posedge tck) begin
    if ($realtime - edge_at < 95) $fatal(1, "clock low for %0.0f ns", $realtime - edge_at);
    edge_at = $realtime;
    saw_tms[n] = tms; saw_tdi[n] = tdi; gave[n] = tdo;
    n = n + 1;
    #20 if (tms !== saw_tms[n-1] || tdi !== saw_tdi[n-1]) $fatal(1, "a wire changed right after the clock");
  end
  always @(negedge tck) if (rst_n) begin
    if ($realtime - edge_at < 95) $fatal(1, "clock high for %0.0f ns", $realtime - edge_at);
    edge_at = $realtime;
    #20 tdo = $urandom;  // TDO changes after the falling edge
  end

  reg [63:0] a, b;
  reg [7:0] v;
  integer r, i, len, first;
  initial begin
    setup;
    pulse_go(0);
    #2000 if (n != 0) $fatal(1, "a clock with nothing queued");
    for (r = 0; r < 150; r = r + 1) begin
      len = 1 + r % 8;
      first = r % 3 == 0 ? 1 + $urandom_range(len - 1) : len;  // sometimes TMS runs out first
      a = {$urandom, $urandom}; b = {$urandom, $urandom};
      n = 0;
      @(negedge clk);
      for (i = 0; i < first; i = i + 1) send(1, a[8*i+:8]);
      for (i = 0; i < len; i = i + 1) send(0, b[8*i+:8]);
      repeat (4) @(negedge clk);
      pulse_go(0);
      #(first * 1700 + 500);
      if (n != 8 * first) $fatal(1, "%0d clocks, want %0d", n, 8 * first);
      if (first < len) begin
        @(negedge clk);
        for (i = first; i < len; i = i + 1) send(1, a[8*i+:8]);
        repeat (4) @(negedge clk);
        pulse_go(0);
        #((len - first) * 1700 + 500);
      end
      if (n != 8 * len || tck !== 0) $fatal(1, "%0d clocks, want %0d", n, 8 * len);
      @(negedge clk);
      for (i = 0; i < len; i = i + 1) begin
        take(0, v);
        if (saw_tms[8*i+:8] !== a[8*i+:8] || saw_tdi[8*i+:8] !== b[8*i+:8]) $fatal(1, "round %0d byte %0d: wrong TMS or TDI", r, i);
        if (v !== gave[8*i+:8]) $fatal(1, "round %0d byte %0d: read %h, want %h", r, i, v, gave[8*i+:8]);
      end
      if (!rx_empty[0]) $fatal(1, "too many bytes");
    end
    $display("jtag: PASS (%0d scans of 1 to 8 bytes)", r);
    $finish;
  end
endmodule
