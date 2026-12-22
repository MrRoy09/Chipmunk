// An HX711 on test/hx711_config.py. It checks the clock and that only go starts a reading.
`default_nettype none
`timescale 1ns / 1ps

module hx711_tb;
  reg data = 1;
  wire [7:0] pads = {6'h3F, data, 1'b1};
  `include "bench.svh"
  wire sck = pad_oe[0] && pad_out[0];

  reg [23:0] value;
  integer n = 0;
  realtime last = 0;
  always @(posedge sck) begin
    if (n == 0 && data) $fatal(1, "a clock before it was ready");
    if ($realtime - last < 200) $fatal(1, "clock low for %0.0f ns", $realtime - last);
    last = $realtime;
    n = n + 1;
    #100 data = n <= 24 ? value[24-n] : 1'b1;
  end
  always @(negedge sck) if (rst_n) begin
    if ($realtime - last < 200 || $realtime - last > 50000) $fatal(1, "clock high for %0.0f ns", $realtime - last);
    last = $realtime;
  end

  reg [7:0] v;
  integer r, i;
  initial begin
    setup;
    #5000 data = 0;
    #100000 if (n != 0) $fatal(1, "a clock without go");
    for (r = 0; r < 60; r = r + 1) begin
      value = r == 0 ? 24'h000000 : r == 1 ? 24'hFFFFFF : 24'($urandom);
      n = 0;
      if (r % 2) begin  // go first, ready later
        @(negedge clk) pulse_go(0);
        #($urandom_range(90000)) if (n != 0) $fatal(1, "a clock too early");
        data = 0;
      end else begin
        data = 0;
        #($urandom_range(20000)) @(negedge clk) pulse_go(0);
      end
      #60000;
      if (n != 25 || sck !== 0) $fatal(1, "%0d clocks, want 25", n);
      @(negedge clk);
      for (i = 2; i >= 0; i = i - 1) begin
        take(0, v);
        if (v !== value[8*i+:8]) $fatal(1, "reading %0d byte %0d: %h, want %h", r, 2 - i, v, value[8*i+:8]);
      end
      if (!rx_empty[0]) $fatal(1, "more than 3 bytes");
    end
    $display("hx711: PASS (%0d readings)", r);
    $finish;
  end
endmodule
