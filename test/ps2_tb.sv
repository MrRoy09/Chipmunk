// A PS/2 keyboard into test/ps2_config.py: every clock rate, wrong parity, and edges lost
// in the middle of a byte.
`default_nettype none
`timescale 1ns / 1ps

module ps2_tb;
  localparam realtime CLK = 16.667;
  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg cfg_we = 0;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0;
  reg [5:0] rx_pop = 0;
  wire [7:0] tx_data = 0;
  wire [5:0] go = 0, tx_push = 0, tx_clear = 0, rx_clear = 0;
  wire [5:0] tx_empty, tx_full, rx_empty, rx_full;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;
  reg kclk = 1, kdata = 1;
  fabric dut (.*, .rx_overflow(), .only_in(5'h1F), .only_out(), .pad_in({2'b11, kdata, kclk, 4'hF}));
  always @(negedge clk) if (pad_oe != 0) $fatal(1, "a listener drives the wires");

  reg [18:0] word;
  reg [1023:0] path;
  integer fd;
  task set(input [10:0] a, input [7:0] b);
    begin cfg_addr = a; cfg_data = b; cfg_we = 1; @(negedge clk) cfg_we = 0; end
  endtask
  task setup;
    begin
      repeat (4) @(negedge clk);
      rst_n = 1;
      if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
      fd = $fopen(path, "r");
      if (fd == 0) $fatal(1, "cannot open config");
      while ($fscanf(fd, "%h\n", word) == 1) set(word[18:8], word[7:0]);
    end
  endtask

  realtime half;
  integer r, cut, bad = 0, lost = 0;
  task key(input [7:0] v, input wrong, input integer edges);
    reg [10:0] f;
    integer i;
    begin
      f = {1'b1, (~^v) ^ wrong, v, 1'b0};
      for (i = 0; i < edges; i = i + 1) begin
        kdata = f[i];
        #(half / 2) kclk = 0;
        #half kclk = 1;
        #(half / 2);
      end
      kdata = 1;
    end
  endtask
  task take(output [7:0] v);
    begin
      if (rx_empty[2]) $fatal(1, "byte %0d did not come", r);
      v = rx_data[23:16];
      rx_pop = 6'b000100; @(negedge clk) rx_pop = 0;
    end
  endtask

  reg [7:0] v, a, b;
  reg wrong;
  initial begin
    setup;
    #250000;
    if (!rx_empty[2]) $fatal(1, "not quiet after setup");
    for (r = 0; r < 36; r = r + 1) begin
      half = 30000 + $urandom_range(20000);  // 10 to 16.7 kHz
      v = r == 0 ? 8'h00 : r == 1 ? 8'hFF : $urandom;
      wrong = $urandom_range(7) == 0;
      if ($urandom_range(9) == 0) begin      // the plug wobbles: some edges, then silence
        cut = 1 + $urandom_range(7);
        key($urandom, 0, cut);
        #300000;
        if (!rx_empty[2]) $fatal(1, "a byte from %0d edges", cut);
        lost = lost + 1;
      end
      key(v, wrong, 11);
      @(negedge clk) take(a); take(b);
      if (a !== v) $fatal(1, "got %h, want %h", a, v);
      if (b !== {1'b1, (~^v) ^ wrong, v[7:2]}) $fatal(1, "%h: second byte %b", v, b);
      if (!rx_empty[2]) $fatal(1, "more than two bytes");
      bad = bad + wrong;
      if (r % 3 == 0) #($urandom_range(400000));  // else the next one at once
    end
    if (bad == 0 || lost == 0) $fatal(1, "a case was never tried");
    $display("ps2: PASS (%0d bytes, %0d with wrong parity, %0d broken off)", r, bad, lost);
    $finish;
  end
endmodule
