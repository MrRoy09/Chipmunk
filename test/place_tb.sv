// Forty random sets of protocols from place.py, written as slowly as a 5 MHz host port
// does. Nobody says go and the wires are quiet, so no byte may appear in any FIFO.
`default_nettype none
`timescale 1ns / 1ps

module place_tb;
  localparam int BYTE = 96;  // clocks per register write
  reg clk = 0, rst_n = 0;
  always #5 clk = ~clk;

  reg cfg_we = 0;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0;
  wire [5:0] tx_empty, rx_empty;
  fabric dut (.clk, .rst_n, .cfg_we, .cfg_addr, .cfg_data, .go(6'h0), .tx_data(8'h00), .tx_push(6'h0),
              .tx_clear(6'h0), .tx_empty, .tx_full(), .rx_data(), .rx_pop(6'h0), .rx_clear(6'h0),
              .rx_empty, .rx_full(), .pad_in(8'hFF), .pad_out(), .pad_oe(), .only_out(), .only_in(5'h1F));

  reg [18:0] word;
  reg [1023:0] path;
  integer fd, sets = 0;
  initial begin
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open config");
    repeat (4) @(negedge clk);
    rst_n = 1;
    while ($fscanf(fd, "%h\n", word) == 1) begin
      if (word == 19'h3FFFF) begin
        repeat (3000) @(negedge clk);
        if (tx_empty !== 6'h3F || rx_empty !== 6'h3F)
          $fatal(1, "set %0d: setting up left junk, rx_empty %b", sets, rx_empty);
        sets = sets + 1;
        rst_n = 0;
        repeat (4) @(negedge clk);
        rst_n = 1;
      end else begin
        {cfg_addr, cfg_data} = word; cfg_we = 1;
        @(negedge clk) cfg_we = 0;
        repeat (BYTE - 1) @(negedge clk);
      end
    end
    if (sets != 40) $fatal(1, "only %0d sets", sets);
    $display("place: PASS (%0d sets of 3 to 5 protocols, quiet while being set up)", sets);
    $finish;
  end
endmodule
