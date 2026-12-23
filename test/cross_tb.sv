// All eight CROSS wires at once with random inputs. Each must come out on the other
// half after a fixed delay: PIN 2, GLUE 1, CROSS 1, GLUE 1, output 1 = 6 clocks.
`default_nettype none
`timescale 1ns / 1ps

module cross_tb;
  localparam int DELAY = 6;
  reg clk = 0, rst_n = 0, cfg_we = 0;
  always #5 clk = ~clk;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0;
  wire [7:0] pad_out, pad_oe;
  wire [5:0] only_out;
  reg [7:0] in = 0;  // by CROSS number
  reg [7:0] past[DELAY];
  fabric dut (.clk, .rst_n, .cfg_we, .cfg_addr, .cfg_data, .go(5'h0), .tx_data(8'h00), .tx_push(5'h0),
              .tx_clear(5'h0), .tx_empty(), .tx_full(), .rx_data(), .rx_pop(5'h0), .rx_clear(5'h0),
              .rx_empty(), .rx_full(), .pad_in({2'b0, in[7:6], 2'b0, in[3:2]}), .pad_out, .pad_oe,
              .only_out, .only_in({in[5:4], in[1:0]}));
  wire [7:0] got = {pad_out[2], only_out[2:0], pad_out[6], only_out[5:3]};

  reg [18:0] word;
  reg [1023:0] path;
  integer fd, i, j;
  initial begin
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    repeat (4) @(negedge clk);
    rst_n = 1;
    while ($fscanf(fd, "%h\n", word) == 1) begin
      {cfg_addr, cfg_data} = word; cfg_we = 1;
      @(negedge clk);
    end
    cfg_we = 0;
    if (pad_oe !== 8'b01000100) $fatal(1, "pad_oe %b", pad_oe);
    for (i = 0; i < 2000; i = i + 1) begin
      if (i >= DELAY && got !== past[DELAY-1]) $fatal(1, "step %0d: got %b, want %b", i, got, past[DELAY-1]);
      in = 8'($urandom);
      for (j = DELAY - 1; j > 0; j = j - 1) past[j] = past[j-1];
      past[0] = in;
      @(negedge clk);
    end
    $display("cross: PASS (8 wires, 2000 random steps)");
    $finish;
  end
endmodule
