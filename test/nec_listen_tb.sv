// An infrared receiver module into test/nec_listen_config.py: messages, repeat codes, a message
// cut short. Everything runs 40 times too fast; the real settings are checked at the start.
`default_nettype none
`timescale 1ns / 1ps

module nec_listen_tb;
  reg ir = 1;
  wire [7:0] pads = 8'hFF;
  `define INS {4'hF, ir}
  `include "bench.svh"
  localparam realtime US = 25;

  real off;
  task flash(input real light, input real dark);
    begin ir = 0; #(light * US) ir = 1; #(dark * US); end
  endtask
  task message(input [31:0] v, input integer count);
    integer i;
    begin
      flash(9000 * off, 4500 * off);
      for (i = 0; i < count; i = i + 1)  // the module makes flashes longer or shorter
        flash(560 * off + $urandom_range(100), v[i] ? 1690 * off - 50 : 560 * off + 50);
      if (count == 32) flash(560, 0);
    end
  endtask

  reg [31:0] v;
  reg [7:0] b;
  integer r, i;
  initial begin
    setup;
    if (dut.g_block[0].u.g_cnt[0].u.period !== 16'd53999 || dut.g_block[0].u.g_cnt[2].u.period !== 16'd59999) $fatal(1, "wrong times");
    set(10'd0, 8'h45); set(10'd1, 8'h05);    // CNT 0: 1350 clocks
    set(10'd16, 8'hDB); set(10'd17, 8'h05);  // CNT 2: 1500 clocks
    #1200000 if (!rx_empty[0]) $fatal(1, "not quiet after setup");
    for (r = 0; r < 10; r = r + 1) begin
      off = 0.92 + 0.04 * (r % 5);
      v = r == 0 ? 32'd0 : r == 1 ? '1 : $urandom;
      if (r % 4 == 3) begin message($urandom, 1 + $urandom_range(6)); #(10000 * US); end
      message(v, 32);
      #(10000 * US);
      flash(9000, 2250); flash(560, 15000);  // the key is held down
      @(negedge clk);
      for (i = 0; i < 4; i = i + 1) begin
        take(0, b);
        if (b !== v[8*i+:8]) $fatal(1, "message %0d byte %0d: %h, want %h", r, i, b, v[8*i+:8]);
      end
      if (!rx_empty[0]) $fatal(1, "message %0d: more than 4 bytes", r);
    end
    $display("nec_listen: PASS (%0d messages, repeat codes ignored)", r);
    $finish;
  end
endmodule
