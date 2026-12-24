// Self-check for shr: UART send, UART receive, the comparator and SPI exchange, all 256 bytes,
// and data_out in the clock of the last shift.
`default_nettype none
`timescale 1ns / 1ps

module shr_tb;
  reg clk = 0, rst_n = 0, lsb_first = 1, start_bit = 1, load = 0, shift = 0, din = 1, empty = 0;
  reg [7:0] data_in = 0, match_value = 0, match_mask = 0;
  wire dout, match;
  wire [7:0] data_out;
  integer v, i;
  reg [9:0] frame;
  reg [7:0] other;

  always #5 clk = ~clk;

  shr dut (.*);

  task check(input ok, input [8*12-1:0] what);
    if (ok !== 1'b1) $fatal(1, "%0s: byte %h bit %0d dout=%b data_out=%h", what, v[7:0], i, dout, data_out);
  endtask

  task do_load(input [7:0] b, input also_shift);
    begin
      data_in = b; load = 1; shift = also_shift;
      @(negedge clk);
      load = 0; shift = 0; data_in = ~b;
    end
  endtask

  // One shift, then two clocks with shift low: nothing may move in those.
  task do_shift(input b);
    begin
      din = b; shift = 1;
      @(negedge clk);
      shift = 0; din = ~b;
      repeat (2) @(negedge clk);
    end
  endtask

  initial begin
    v = 0; i = 0;
    repeat (2) @(negedge clk);
    rst_n = 1;
    #1 check(dout, "reset idle");
    start_bit = 0;
    #1 check(dout, "reset idle");

    for (v = 0; v < 256; v = v + 1) begin
      // UART send: 0, b0..b7, 1, then idle 1s. Odd bytes load while shifting.
      lsb_first = 1; start_bit = 1;
      frame = {1'b1, v[7:0], 1'b0};
      do_load(v[7:0], v[0]);
      for (i = 0; i < 13; i = i + 1) begin
        check(dout === (i < 10 ? frame[i] : 1'b1), "uart send");
        do_shift(1'b1);
      end

      // UART receive: start bit plus 8 data bits is 9 shifts.
      for (i = 0; i < 9; i = i + 1) do_shift(frame[i]);
      check(data_out === v[7:0], "uart recv");

      // The comparator, on the byte just received: equal, one bit off, that bit
      // masked out, and no mask at all.
      match_value = v[7:0]; match_mask = 8'hFF;
      #1 check(match === 1'b1, "match equal");
      match_value = v[7:0] ^ (8'd1 << (v % 8));
      #1 check(match === 1'b0, "match differ");
      match_mask = ~(8'd1 << (v % 8));
      #1 check(match === 1'b1, "match masked");
      match_value = ~v[7:0]; match_mask = 8'h00;
      #1 check(match === 1'b1, "match nomask");

      // SPI, b7 first: send v while receiving another byte.
      lsb_first = 0; start_bit = 0;
      other = v[7:0] ^ 8'hA6;
      do_load(v[7:0], v[0]);
      for (i = 7; i >= 0; i = i - 1) begin
        check(dout === v[i], "spi send");
        if (i == 0) begin  // in the clock of the last shift data_out is already whole, unless a load wins
          din = other[0]; shift = 1;
          #1 check(data_out === other, "with shift");
          load = 1;
          #1 check(data_out === {v[0], other[7:1]}, "with load");
          load = 0;
        end
        do_shift(other[i]);
      end
      check(data_out === other, "spi recv");
    end
    // A load with nothing waiting: the line stays idle, with and without a start bit.
    empty = 1;
    for (v = 0; v < 2; v = v + 1) begin
      start_bit = v[0];
      do_load(8'h00, 1'b0);
      for (i = 0; i < 10; i = i + 1) begin
        check(dout, "empty load");
        do_shift(1'b1);
      end
    end
    $display("shr: PASS (256 bytes: uart send, uart receive, comparator, spi exchange; an empty load)");
    $finish;
  end
endmodule
